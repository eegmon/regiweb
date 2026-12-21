from django.db import models
from django.conf import settings
from django.db.models import Q
from django.utils import timezone
import uuid


class PopupNotice(models.Model):
	title = models.CharField(max_length=200)
	image_url = models.URLField(blank=True)
	image = models.ImageField(upload_to="popup_notices/", blank=True)
	content = models.TextField()
	is_active = models.BooleanField(default=True)
	starts_at = models.DateTimeField(null=True, blank=True)
	ends_at = models.DateTimeField(null=True, blank=True)
	created_at = models.DateTimeField(auto_now_add=True)
	updated_at = models.DateTimeField(auto_now=True)


class MealApiConfiguration(models.Model):
	id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
	api_key = models.CharField(max_length=255, verbose_name="NEIS API 키")

	class Meta:
		verbose_name = "급식 API 설정"
		verbose_name_plural = "급식 API 설정"

	def __str__(self):
		return "NEIS 급식 API 설정"


class Event(models.Model):
	title = models.CharField(max_length=100)
	description = models.TextField(blank=True)
	start = models.DateTimeField()
	end = models.DateTimeField()
	color = models.CharField(max_length=20, default="#3788d8")

	class Meta:
		ordering = ["start", "end"]

	def __str__(self):
		return self.title


class Program(models.Model):
	title = models.CharField(max_length=150)
	description = models.TextField(blank=True)
	display_order = models.PositiveIntegerField(default=0, verbose_name="표시 순서")
	max_reservations = models.PositiveIntegerField(default=20, verbose_name="최대 예약 인원")
	reservation_open = models.BooleanField(default=True, verbose_name="예약 접수 중")
	reservation_deadline = models.DateTimeField(null=True, blank=True, verbose_name="예약 마감 시각")
	created_at = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ["display_order", "-created_at"]

	def __str__(self):
		return self.title

	@property
	def is_reservation_open(self):
		return self.reservation_open and (
			self.reservation_deadline is None or self.reservation_deadline >= timezone.now()
		)


class ProgramTimeSlot(models.Model):
	program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name="time_slots")
	starts_at = models.DateTimeField(verbose_name="시작 시각")
	ends_at = models.DateTimeField(verbose_name="종료 시각")
	max_reservations = models.PositiveIntegerField(
		null=True, blank=True, verbose_name="최대 예약 인원(비우면 프로그램 정원 사용)"
	)
	is_active = models.BooleanField(default=True, verbose_name="예약 가능")

	class Meta:
		ordering = ["starts_at"]
		constraints = [
			models.UniqueConstraint(fields=["program", "starts_at", "ends_at"], name="unique_program_time_slot"),
		]

	def __str__(self):
		return f"{self.program.title} · {self.starts_at:%Y-%m-%d %H:%M}"

	@property
	def capacity(self):
		return self.max_reservations if self.max_reservations is not None else self.program.max_reservations


class Reservation(models.Model):
	class Status(models.TextChoices):
		PENDING = "pending", "승인 대기"
		CONFIRMED = "confirmed", "예약 확정"
		WAITLISTED = "waitlisted", "대기 예약"
		CANCELLED = "cancelled", "취소"
		CHECKED_IN = "checked_in", "입장 완료"

	ACTIVE_STATUSES = (
		Status.PENDING,
		Status.CONFIRMED,
		Status.WAITLISTED,
		Status.CHECKED_IN,
	)

	time_slot = models.ForeignKey(ProgramTimeSlot, on_delete=models.CASCADE, related_name="reservations")
	user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="program_reservations")
	attendee_name = models.CharField(max_length=100, verbose_name="예약자 이름")
	student_id = models.CharField(max_length=30, verbose_name="학번")
	phone_number = models.CharField(max_length=20, blank=True, default="", verbose_name="전화번호")
	status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
	qr_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
	created_at = models.DateTimeField(auto_now_add=True)
	updated_at = models.DateTimeField(auto_now=True)

	class Meta:
		ordering = ["created_at"]
		constraints = [
			models.UniqueConstraint(
				fields=["time_slot", "user"],
				condition=Q(status__in=["pending", "confirmed", "waitlisted", "checked_in"]),
				name="unique_active_slot_reservation",
			),
		]

	def __str__(self):
		return f"{self.attendee_name} · {self.time_slot} ({self.get_status_display()})"
