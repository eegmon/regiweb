from datetime import timedelta
import json
import os
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .admin import MealApiConfigurationAdminForm
from .models import MealApiConfiguration, PopupNotice, Program, ProgramTimeSlot, Reservation


class ProgramReservationTests(TestCase):
	def setUp(self):
		user_model = get_user_model()
		self.member = user_model.objects.create_user(username="member", password="password")
		self.next_member = user_model.objects.create_user(username="next", password="password")
		self.staff = user_model.objects.create_user(username="staff", password="password", is_staff=True)
		self.program = Program.objects.create(title="파이썬 워크숍", max_reservations=1)
		starts_at = timezone.now() + timedelta(days=2)
		self.slot = ProgramTimeSlot.objects.create(
			program=self.program,
			starts_at=starts_at,
			ends_at=starts_at + timedelta(hours=1),
		)

	def test_full_slot_uses_waitlist_and_promotes_after_cancellation(self):
		self.client.force_login(self.member)
		response = self.client.post(reverse("make_reservation", args=[self.slot.pk]), {
			"attendee_name": "첫 신청자",
			"student_id": "10001",
			"phone_number": "010-1234-5678",
		})
		self.assertRedirects(response, reverse("my_reservations"))
		first = Reservation.objects.get(user=self.member)
		self.assertEqual(first.status, Reservation.Status.PENDING)
		self.assertEqual(first.phone_number, "010-1234-5678")

		self.client.force_login(self.next_member)
		self.client.post(reverse("make_reservation", args=[self.slot.pk]), {
			"attendee_name": "대기 신청자",
			"student_id": "10002",
			"phone_number": "010-2345-6789",
		})
		waiting = Reservation.objects.get(user=self.next_member)
		self.assertEqual(waiting.status, Reservation.Status.WAITLISTED)
		response = self.client.get(reverse("my_reservations"))
		self.assertContains(response, "대기 순번 1번")

		self.client.force_login(self.member)
		self.client.post(reverse("cancel_my_reservation", args=[first.pk]))
		waiting.refresh_from_db()
		self.assertEqual(waiting.status, Reservation.Status.PENDING)

	def test_phone_number_is_required_for_reservation(self):
		self.client.force_login(self.member)
		response = self.client.post(reverse("make_reservation", args=[self.slot.pk]), {
			"attendee_name": "신청자",
			"student_id": "10003",
		})

		self.assertEqual(response.status_code, 200)
		self.assertTrue(response.context["form"].has_error("phone_number"))
		self.assertFalse(Reservation.objects.filter(user=self.member).exists())

	def test_staff_approves_and_checks_in_with_qr(self):
		reservation = Reservation.objects.create(
			time_slot=self.slot,
			user=self.member,
			attendee_name="예약자",
			student_id="10001",
		)
		self.client.force_login(self.staff)
		response = self.client.post(
			reverse("manage_reservation_status", args=[reservation.pk]), {"action": "approve"}
		)
		self.assertRedirects(response, reverse("reservation_dashboard"))
		reservation.refresh_from_db()
		self.assertEqual(reservation.status, Reservation.Status.CONFIRMED)

		qr_response = self.client.get(reverse("reservation_qr", args=[reservation.pk]))
		self.assertEqual(qr_response["Content-Type"], "image/png")
		verify_response = self.client.post(reverse("reservation_verify", args=[reservation.qr_token]))
		self.assertRedirects(verify_response, reverse("reservation_verify", args=[reservation.qr_token]))
		reservation.refresh_from_db()
		self.assertEqual(reservation.status, Reservation.Status.CHECKED_IN)

	def test_qr_verification_requires_staff(self):
		reservation = Reservation.objects.create(
			time_slot=self.slot,
			user=self.member,
			attendee_name="예약자",
			student_id="10001",
			status=Reservation.Status.CONFIRMED,
		)
		verify_url = reverse("reservation_verify", args=[reservation.qr_token])

		response = self.client.get(verify_url)
		self.assertEqual(response.status_code, 302)

		self.client.force_login(self.member)
		self.assertEqual(self.client.get(verify_url).status_code, 302)
		self.assertEqual(self.client.post(verify_url).status_code, 302)
		reservation.refresh_from_db()
		self.assertEqual(reservation.status, Reservation.Status.CONFIRMED)

		self.client.force_login(self.staff)
		self.assertEqual(self.client.get(verify_url).status_code, 200)

	def test_staff_can_cancel_reservation(self):
		reservation = Reservation.objects.create(
			time_slot=self.slot,
			user=self.member,
			attendee_name="예약자",
			student_id="10001",
		)
		self.client.force_login(self.staff)

		response = self.client.post(
			reverse("manage_reservation_status", args=[reservation.pk]),
			{"action": "cancel"},
		)

		self.assertRedirects(response, reverse("reservation_dashboard"))
		reservation.refresh_from_db()
		self.assertEqual(reservation.status, Reservation.Status.CANCELLED)

	def test_staff_can_change_program_display_order(self):
		second_program = Program.objects.create(
			title="두 번째 프로그램",
			display_order=1,
		)
		self.client.force_login(self.staff)
		response = self.client.post(reverse("reservation_dashboard"), {
			"action": "save_program",
			"program_id": self.program.pk,
			"title": self.program.title,
			"description": "",
			"display_order": "2",
			"max_reservations": "1",
			"reservation_open": "on",
			"reservation_deadline": "",
		})
		self.assertRedirects(response, reverse("reservation_dashboard"))
		self.program.refresh_from_db()
		self.assertEqual(self.program.display_order, 2)

		response = self.client.get(reverse("reservation_programs"))
		self.assertEqual(
			[entry["program"].pk for entry in response.context["program_data"]],
			[second_program.pk, self.program.pk],
		)

	def test_only_staff_can_open_management_dashboard(self):
		self.client.force_login(self.member)
		response = self.client.get(reverse("reservation_dashboard"))
		self.assertEqual(response.status_code, 302)

		Reservation.objects.create(
			time_slot=self.slot,
			user=self.member,
			attendee_name="검색 대상",
			student_id="10001",
			phone_number="010-9876-5432",
		)
		self.client.force_login(self.staff)
		response = self.client.get(reverse("reservation_dashboard"), {"q": "10001"})
		self.assertEqual(response.status_code, 200)
		self.assertContains(response, "검색 대상")
		self.assertContains(response, "010-9876-5432")
		phone_search_response = self.client.get(
			reverse("reservation_dashboard"), {"q": "9876"}
		)
		self.assertContains(phone_search_response, "검색 대상")
		expected_datetime = timezone.localtime(self.slot.starts_at).strftime("%Y-%m-%dT%H:%M")
		self.assertContains(response, f'value="{expected_datetime}"')

	def test_staff_can_filter_reservations_by_status(self):
		pending = Reservation.objects.create(
			time_slot=self.slot,
			user=self.member,
			attendee_name="승인 대기자",
			student_id="10001",
		)
		Reservation.objects.create(
			time_slot=self.slot,
			user=self.next_member,
			attendee_name="확정 예약자",
			student_id="10002",
			status=Reservation.Status.CONFIRMED,
		)
		self.client.force_login(self.staff)

		response = self.client.get(
			reverse("reservation_dashboard"), {"status": Reservation.Status.PENDING}
		)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(
			list(response.context["reservations"].values_list("pk", flat=True)),
			[pending.pk],
		)
		self.assertContains(response, 'option value="pending" selected')

	def test_program_list_is_public_and_qr_is_limited_to_its_owner(self):
		response = self.client.get(reverse("reservation_programs"))
		self.assertEqual(response.status_code, 200)
		self.assertContains(response, self.program.title)

		reservation = Reservation.objects.create(
			time_slot=self.slot,
			user=self.member,
			attendee_name="예약자",
			student_id="10001",
			phone_number="010-9876-5432",
			status=Reservation.Status.CONFIRMED,
		)
		self.client.force_login(self.next_member)
		response = self.client.get(reverse("reservation_qr", args=[reservation.pk]))
		self.assertEqual(response.status_code, 403)

	def test_staff_can_manage_capacity_and_time_slots(self):
		self.client.force_login(self.staff)
		future = timezone.localtime(timezone.now() + timedelta(days=4))
		starts_at = future.strftime("%Y-%m-%dT%H:%M")
		ends_at = (future + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")
		response = self.client.post(reverse("reservation_dashboard"), {
			"action": "save_program",
			"program_id": self.program.pk,
			"title": self.program.title,
			"description": "워크숍 안내",
			"display_order": "0",
			"max_reservations": "5",
			"reservation_deadline": "",
			"reservation_open": "on",
		})
		self.assertRedirects(response, reverse("reservation_dashboard"))
		self.program.refresh_from_db()
		self.assertEqual(self.program.max_reservations, 5)

		self.client.post(reverse("reservation_dashboard"), {
			"action": "add_slot",
			"program_id": self.program.pk,
			"starts_at": starts_at,
			"ends_at": ends_at,
			"max_reservations": "3",
			"is_active": "on",
		})
		new_slot = ProgramTimeSlot.objects.get(program=self.program, max_reservations=3)
		self.assertTrue(new_slot.is_active)

		updated_start = (future + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
		updated_end = (future + timedelta(days=1, hours=2)).strftime("%Y-%m-%dT%H:%M")
		self.client.post(reverse("reservation_dashboard"), {
			"action": "update_slot",
			"slot_id": new_slot.pk,
			"starts_at": updated_start,
			"ends_at": updated_end,
			"max_reservations": "4",
		})
		new_slot.refresh_from_db()
		self.assertEqual(new_slot.max_reservations, 4)
		self.assertFalse(new_slot.is_active)


class PopupNoticeTests(TestCase):
	def test_active_notice_is_rendered_on_homepage(self):
		notice = PopupNotice.objects.create(
			title="안내 공지",
			content="홈페이지 팝업 내용",
		)

		response = self.client.get(reverse("main"))

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.context["popup_notice"], notice)
		self.assertContains(response, 'id="popup-notice"')
		self.assertContains(response, "홈페이지 팝업 내용")

	def test_inactive_or_out_of_schedule_notice_is_not_rendered(self):
		now = timezone.now()
		PopupNotice.objects.create(
			title="비활성 공지",
			content="숨겨진 내용",
			is_active=False,
		)
		PopupNotice.objects.create(
			title="아직 시작 전",
			content="예정된 내용",
			starts_at=now + timedelta(days=1),
		)
		PopupNotice.objects.create(
			title="종료된 공지",
			content="지난 내용",
			ends_at=now - timedelta(days=1),
		)

		response = self.client.get(reverse("main"))

		self.assertIsNone(response.context["popup_notice"])
		self.assertNotContains(response, 'id="popup-notice"')


class MealApiTests(TestCase):
	def setUp(self):
		from .views import MEAL_CACHE

		MEAL_CACHE.clear()

	def tearDown(self):
		from .views import MEAL_CACHE

		MEAL_CACHE.clear()

	@patch("webpage.views.urllib.request.urlopen")
	def test_database_api_key_takes_precedence_over_environment(self, mock_urlopen):
		MealApiConfiguration.objects.create(api_key="database-key")
		mock_response = mock_urlopen.return_value.__enter__.return_value
		mock_response.read.return_value = json.dumps({"mealServiceDietInfo": []}).encode()

		with patch.dict(os.environ, {"NEIS_API_KEY": "environment-key"}):
			response = self.client.get(reverse("meal_api"), {"date": "20261221"})

		self.assertEqual(response.status_code, 200)
		request_url = mock_urlopen.call_args.args[0]
		self.assertEqual(parse_qs(urlsplit(request_url).query)["KEY"], ["database-key"])

	def test_blank_admin_key_keeps_existing_database_key(self):
		configuration = MealApiConfiguration.objects.create(api_key="saved-key")
		form = MealApiConfigurationAdminForm(data={"api_key": ""}, instance=configuration)

		self.assertTrue(form.is_valid(), form.errors)
		self.assertEqual(form.cleaned_data["api_key"], "saved-key")

	@patch("webpage.views.urllib.request.urlopen")
	def test_returns_all_meals_for_requested_date(self, mock_urlopen):
		rows = [
			{
				"MLSV_YMD": "20261221",
				"MMEAL_SC_CODE": str(code),
				"MMEAL_SC_NM": name,
				"DDISH_NM": f"{name} 메뉴",
				"CAL_INFO": f"{code} kcal",
			}
			for code, name in ((3, "석식"), (1, "조식"), (2, "중식"))
		]
		rows.append({
			"MLSV_YMD": "20261220",
			"MMEAL_SC_CODE": "2",
			"MMEAL_SC_NM": "중식",
			"DDISH_NM": "다른 날짜",
			"CAL_INFO": "",
		})
		mock_response = mock_urlopen.return_value.__enter__.return_value
		mock_response.read.return_value = json.dumps({
			"mealServiceDietInfo": [{}, {"row": rows}],
		}).encode()
		MealApiConfiguration.objects.create(api_key="database-key")

		response = self.client.get(reverse("meal_api"), {"date": "20261221"})

		self.assertEqual(response.status_code, 200)
		self.assertEqual(
			[meal["meal_name"] for meal in response.json()["meals"]],
			["조식", "중식", "석식"],
		)
		self.assertEqual(
			[meal["dish"] for meal in response.json()["meals"]],
			["조식 메뉴", "중식 메뉴", "석식 메뉴"],
		)
