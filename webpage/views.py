from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.http import JsonResponse, HttpResponse, HttpResponseForbidden
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.views.decorators.http import require_POST
from io import BytesIO
import qrcode
from .models import Event, MealApiConfiguration
import json
import os
import urllib.parse
import urllib.request
import urllib.error
from datetime import datetime, timedelta

from .models import PopupNotice, Program, ProgramTimeSlot, Reservation
from .forms import ReservationForm, ProgramManagementForm, ProgramTimeSlotForm

# Create your views here.
def privacy_policy_view(request):
    return render(request, 'privacy_policy/privacy_policy.html')
def calendar(request):
    return render(request, "calendar.html")

def minigame_view(request):
    return render(request, 'minigame/minigame.html')

def introduce_view(request):
    return render(request, 'introduce/index.html')

def calendar_view(request):
    return render(request, 'calendar/calendar.html')

def main_view(request):
    now = timezone.now()
    popup_notice = (
        PopupNotice.objects.filter(is_active=True)
        .filter(Q(starts_at__isnull=True) | Q(starts_at__lte=now))
        .filter(Q(ends_at__isnull=True) | Q(ends_at__gte=now))
        .first()
    )
    return render(request, 'main/main.html', {'popup_notice': popup_notice})


MEAL_CACHE = {}


def meal_api(request):
    date = request.GET.get('date', timezone.localdate().strftime('%Y%m%d'))
    try:
        parsed_date = datetime.strptime(date, '%Y%m%d')
    except ValueError:
        return JsonResponse({'error': '유효하지 않은 날짜입니다.'}, status=400)

    cache_key = date
    cached = MEAL_CACHE.get(cache_key)
    if cached and timezone.now() < cached['expires_at']:
        return JsonResponse(cached['data'])

    meal_api_configuration = MealApiConfiguration.objects.first()
    api_key = (
        meal_api_configuration.api_key
        if meal_api_configuration and meal_api_configuration.api_key
        else os.getenv('NEIS_API_KEY')
    )
    if not api_key:
        return JsonResponse({'error': '급식 API 설정이 완료되지 않았습니다.'}, status=503)

    params = urllib.parse.urlencode({
        'Type': 'json',
        'pIndex': 1,
        'pSize': 10,
        'ATPT_OFCDC_SC_CODE': 'J10',
        'SD_SCHUL_CODE': '7530851',
        'MLSV_YMD': date,
        'KEY': api_key,
    })
    api_url = 'https://open.neis.go.kr/hub/mealServiceDietInfo?' + params

    try:
        with urllib.request.urlopen(api_url, timeout=8) as response:
            data = json.loads(response.read().decode('utf-8'))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError):
        return JsonResponse({'error': '급식 정보를 가져오지 못했습니다.'}, status=502)

    meals = data.get('mealServiceDietInfo')
    if not meals:
        result = {'status': 'empty', 'date': date}
    else:
        rows = meals[1].get('row', []) if len(meals) > 1 else []
        rows = [row for row in rows if row.get('MLSV_YMD') == date]
        if not rows:
            result = {'status': 'empty', 'date': date}
        else:
            rows.sort(key=lambda row: row.get('MMEAL_SC_CODE', ''))
            result = {
                'status': 'ok',
                'date': date,
                'meals': [
                    {
                        'meal_name': row.get('MMEAL_SC_NM', ''),
                        'dish': row.get('DDISH_NM', ''),
                        'calories': row.get('CAL_INFO', ''),
                    }
                    for row in rows
                ],
            }

    MEAL_CACHE[cache_key] = {
        'expires_at': timezone.now() + timedelta(minutes=10),
        'data': result,
    }
    return JsonResponse(result)

def event_list(request):
    events = Event.objects.all()

    data = []

    for event in events:
        data.append({
            "id": event.id,
            "title": event.title,
            "start": event.start.isoformat(),
            "end": event.end.isoformat(),
            "color": event.color,
        })

    return JsonResponse(data, safe=False)


def add_event(request):
    if request.method != "POST":
        return JsonResponse({"status": "error", "error": "POST required"}, status=405)

    # require authenticated user
    if not request.user or not request.user.is_authenticated:
        return JsonResponse({"status": "error", "error": "authentication required"}, status=401)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"status": "error", "error": "invalid json"}, status=400)

    title = data.get("title")
    if not title or not title.strip():
        return JsonResponse({"status": "error", "error": "title required"}, status=400)

    start_raw = data.get("start")
    end_raw = data.get("end")

    if not start_raw:
        return JsonResponse({"status": "error", "error": "start required"}, status=400)

    start_dt = parse_datetime(start_raw)
    end_dt = parse_datetime(end_raw) if end_raw else None

    if start_dt is None:
        return JsonResponse({"status": "error", "error": "invalid start datetime"}, status=400)
    if end_raw and end_dt is None:
        return JsonResponse({"status": "error", "error": "invalid end datetime"}, status=400)

    # make timezone-aware if naive
    if timezone.is_naive(start_dt):
        start_dt = timezone.make_aware(start_dt, timezone.get_current_timezone())
    if end_dt and timezone.is_naive(end_dt):
        end_dt = timezone.make_aware(end_dt, timezone.get_current_timezone())

    if end_dt and end_dt < start_dt:
        return JsonResponse({"status": "error", "error": "end before start"}, status=400)

    color = data.get("color", "#3788d8")

    event = Event.objects.create(
        title=title.strip(),
        start=start_dt,
        end=end_dt,
        color=color,
    )

    return JsonResponse({"status": "success", "id": event.id})


def _seat_counts(slot):
    reservations = slot.reservations.all()
    occupied = reservations.filter(status__in=[
        Reservation.Status.PENDING,
        Reservation.Status.CONFIRMED,
        Reservation.Status.CHECKED_IN,
    ]).count()
    waiting = reservations.filter(status=Reservation.Status.WAITLISTED).count()
    return occupied, waiting


def reservation_programs(request):
    programs = Program.objects.prefetch_related("time_slots").order_by(
        "display_order", "-created_at", "pk"
    )
    program_data = []
    for program in programs:
        slots = []
        for slot in program.time_slots.all():
            occupied, waiting = _seat_counts(slot)
            slots.append({
                "slot": slot,
                "occupied": occupied,
                "waiting": waiting,
                "remaining": max(0, slot.capacity - occupied),
            })
        program_data.append({"program": program, "slots": slots})
    return render(request, "reservations/programs.html", {
        "program_data": program_data,
        "now": timezone.now(),
    })


@login_required(login_url="login")
def make_reservation(request, slot_id):
    slot = get_object_or_404(ProgramTimeSlot.objects.select_related("program"), pk=slot_id)
    if request.method == "POST":
        form = ReservationForm(request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    locked_slot = ProgramTimeSlot.objects.select_for_update().select_related("program").get(pk=slot.pk)
                    if not locked_slot.is_active or not locked_slot.program.is_reservation_open:
                        messages.error(request, "현재 예약을 접수하지 않는 프로그램입니다.")
                        return redirect("reservation_programs")
                    if locked_slot.starts_at <= timezone.now():
                        messages.error(request, "이미 시작한 시간대는 예약할 수 없습니다.")
                        return redirect("reservation_programs")
                    existing = Reservation.objects.filter(
                        time_slot=locked_slot, user=request.user
                    ).exclude(status=Reservation.Status.CANCELLED).exists()
                    if existing:
                        messages.error(request, "이미 해당 시간대에 예약 또는 대기 중입니다.")
                        return redirect("my_reservations")
                    occupied, _ = _seat_counts(locked_slot)
                    status = (
                        Reservation.Status.PENDING
                        if occupied < locked_slot.capacity
                        else Reservation.Status.WAITLISTED
                    )
                    reservation = Reservation.objects.create(
                        time_slot=locked_slot,
                        user=request.user,
                        attendee_name=form.cleaned_data["attendee_name"].strip(),
                        student_id=form.cleaned_data["student_id"].strip(),
                        phone_number=form.cleaned_data["phone_number"].strip(),
                        status=status,
                    )
                if reservation.status == Reservation.Status.WAITLISTED:
                    messages.success(request, "정원이 마감되어 대기 예약으로 등록했습니다.")
                else:
                    messages.success(request, "예약 신청이 접수되었습니다. 관리자 승인 후 확정됩니다.")
                return redirect("my_reservations")
            except ProgramTimeSlot.DoesNotExist:
                messages.error(request, "시간대 정보를 찾을 수 없습니다.")
                return redirect("reservation_programs")
    else:
        form = ReservationForm(initial={
            "attendee_name": request.user.get_full_name() or request.user.get_username(),
        })
    occupied, waiting = _seat_counts(slot)
    return render(request, "reservations/book.html", {
        "slot": slot,
        "occupied": occupied,
        "remaining": max(0, slot.capacity - occupied),
        "waiting": waiting,
        "form": form,
    })


@login_required(login_url="login")
def my_reservations(request):
    reservations = list(Reservation.objects.filter(user=request.user).select_related(
        "time_slot", "time_slot__program"
    ))
    for reservation in reservations:
        if reservation.status == Reservation.Status.WAITLISTED:
            reservation.waiting_position = Reservation.objects.filter(
                time_slot=reservation.time_slot,
                status=Reservation.Status.WAITLISTED,
            ).filter(
                Q(created_at__lt=reservation.created_at)
                | Q(created_at=reservation.created_at, pk__lte=reservation.pk)
            ).count()
    return render(request, "reservations/mine.html", {"reservations": reservations})


@login_required(login_url="login")
@require_POST
def cancel_my_reservation(request, reservation_id):
    with transaction.atomic():
        reservation = get_object_or_404(
            Reservation.objects.select_related("time_slot", "time_slot__program"),
            pk=reservation_id, user=request.user,
        )
        ProgramTimeSlot.objects.select_for_update().get(pk=reservation.time_slot_id)
        reservation = Reservation.objects.select_for_update().get(pk=reservation.pk)
        if reservation.status in [Reservation.Status.PENDING, Reservation.Status.CONFIRMED,
                                  Reservation.Status.WAITLISTED]:
            frees_seat = reservation.status != Reservation.Status.WAITLISTED
            reservation.status = Reservation.Status.CANCELLED
            reservation.save(update_fields=["status", "updated_at"])
            if frees_seat:
                _promote_waitlist(reservation.time_slot)
            messages.success(request, "예약을 취소했습니다.")
        else:
            messages.error(request, "현재 상태에서는 취소할 수 없습니다.")
    return redirect("my_reservations")


def _promote_waitlist(slot):
    occupied, _ = _seat_counts(slot)
    while occupied < slot.capacity:
        next_reservation = slot.reservations.filter(
            status=Reservation.Status.WAITLISTED
        ).order_by("created_at").first()
        if next_reservation is None:
            break
        next_reservation.status = Reservation.Status.PENDING
        next_reservation.save(update_fields=["status", "updated_at"])
        occupied += 1


@login_required(login_url="login")
def reservation_qr(request, reservation_id):
    reservation = get_object_or_404(
        Reservation.objects.select_related("user", "time_slot__program"), pk=reservation_id
    )
    if not (request.user.is_staff or reservation.user_id == request.user.id):
        return HttpResponseForbidden("예약자만 QR을 확인할 수 있습니다.")
    if reservation.status not in [Reservation.Status.CONFIRMED, Reservation.Status.CHECKED_IN]:
        return HttpResponseForbidden("확정된 예약만 QR을 발급할 수 있습니다.")
    verify_url = request.build_absolute_uri(reverse("reservation_verify", args=[reservation.qr_token]))
    image = qrcode.make(verify_url)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    response = HttpResponse(buffer.getvalue(), content_type="image/png")
    response["Cache-Control"] = "private, no-store"
    return response


@staff_member_required(login_url="login")
def reservation_dashboard(request):
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "add_program":
            form = ProgramManagementForm(request.POST)
            if form.is_valid():
                form.save()
                messages.success(request, "프로그램을 추가했습니다.")
            else:
                messages.error(request, "프로그램 정보를 확인해 주세요.")
        elif action == "save_program":
            program = get_object_or_404(Program, pk=request.POST.get("program_id"))
            form = ProgramManagementForm(request.POST, instance=program)
            if form.is_valid():
                form.save()
                messages.success(request, "프로그램 설정을 저장했습니다.")
            else:
                messages.error(request, "프로그램 설정을 확인해 주세요.")
        elif action == "add_slot":
            program = get_object_or_404(Program, pk=request.POST.get("program_id"))
            form = ProgramTimeSlotForm(request.POST)
            if form.is_valid():
                duplicate = ProgramTimeSlot.objects.filter(
                    program=program,
                    starts_at=form.cleaned_data["starts_at"],
                    ends_at=form.cleaned_data["ends_at"],
                ).exists()
                if duplicate:
                    messages.error(request, "같은 시작·종료 시각의 시간대가 이미 있습니다.")
                else:
                    slot = form.save(commit=False)
                    slot.program = program
                    slot.save()
                    messages.success(request, "예약 시간대를 추가했습니다.")
            else:
                messages.error(request, "시간대 입력을 확인해 주세요.")
        elif action == "update_slot":
            slot = get_object_or_404(ProgramTimeSlot, pk=request.POST.get("slot_id"))
            form = ProgramTimeSlotForm(request.POST, instance=slot)
            if form.is_valid():
                duplicate = ProgramTimeSlot.objects.filter(
                    program=slot.program,
                    starts_at=form.cleaned_data["starts_at"],
                    ends_at=form.cleaned_data["ends_at"],
                ).exclude(pk=slot.pk).exists()
                if duplicate:
                    messages.error(request, "같은 시작·종료 시각의 시간대가 이미 있습니다.")
                else:
                    form.save()
                    messages.success(request, "시간대를 수정했습니다.")
            else:
                messages.error(request, "시간대 입력을 확인해 주세요.")
        return redirect("reservation_dashboard")

    query = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "").strip()
    reservations = Reservation.objects.select_related("time_slot__program", "user")
    if query:
        reservations = reservations.filter(
            Q(attendee_name__icontains=query)
            | Q(student_id__icontains=query)
            | Q(phone_number__icontains=query)
        )
    if status_filter:
        reservations = reservations.filter(status=status_filter)
    reservations = reservations.order_by("time_slot__starts_at", "created_at")
    programs = Program.objects.prefetch_related("time_slots").order_by(
        "display_order", "-created_at", "pk"
    )
    program_data = []
    for program in programs:
        slot_data = []
        for slot in program.time_slots.all():
            occupied, waiting = _seat_counts(slot)
            slot_data.append({
                "slot": slot,
                "occupied": occupied,
                "waiting": waiting,
                "remaining": max(0, slot.capacity - occupied),
                "reservations": slot.reservations.select_related("user").order_by("created_at"),
            })
        program_data.append({
            "program": program,
            "program_form": ProgramManagementForm(instance=program),
            "slot_form": ProgramTimeSlotForm(),
            "slots": slot_data,
        })
    return render(request, "reservations/manage.html", {
        "program_data": program_data,
        "new_program_form": ProgramManagementForm(),
        "reservations": reservations,
        "query": query,
        "status_filter": status_filter,
        "status_choices": Reservation.Status.choices,
        "admin_stats": {
            "programs": len(program_data),
            "pending": Reservation.objects.filter(status=Reservation.Status.PENDING).count(),
            "confirmed": Reservation.objects.filter(status=Reservation.Status.CONFIRMED).count(),
            "waitlisted": Reservation.objects.filter(status=Reservation.Status.WAITLISTED).count(),
        },
    })


@staff_member_required(login_url="login")
@require_POST
def manage_reservation_status(request, reservation_id):
    action = request.POST.get("action")
    with transaction.atomic():
        reservation = get_object_or_404(Reservation.objects.select_related("time_slot"), pk=reservation_id)
        ProgramTimeSlot.objects.select_for_update().get(pk=reservation.time_slot_id)
        reservation = Reservation.objects.select_for_update().get(pk=reservation.pk)
        if action == "approve" and reservation.status == Reservation.Status.PENDING:
            reservation.status = Reservation.Status.CONFIRMED
            reservation.save(update_fields=["status", "updated_at"])
            messages.success(request, "예약을 승인했습니다.")
        elif action == "cancel" and reservation.status in Reservation.ACTIVE_STATUSES:
            frees_seat = reservation.status != Reservation.Status.WAITLISTED
            reservation.status = Reservation.Status.CANCELLED
            reservation.save(update_fields=["status", "updated_at"])
            if frees_seat:
                _promote_waitlist(reservation.time_slot)
            messages.success(request, "예약을 취소했습니다.")
        else:
            messages.error(request, "요청한 상태 변경을 처리할 수 없습니다.")
    return redirect("reservation_dashboard")


@staff_member_required(login_url="login")
def reservation_verify(request, token):
    reservation = get_object_or_404(
        Reservation.objects.select_related("time_slot__program"), qr_token=token
    )
    if request.method == "POST":
        with transaction.atomic():
            reservation = Reservation.objects.select_for_update().get(pk=reservation.pk)
            if reservation.status == Reservation.Status.CONFIRMED:
                reservation.status = Reservation.Status.CHECKED_IN
                reservation.save(update_fields=["status", "updated_at"])
                messages.success(request, "QR 검증이 완료되어 입장 처리했습니다.")
            elif reservation.status == Reservation.Status.CHECKED_IN:
                messages.info(request, "이미 입장 처리된 예약입니다.")
            else:
                messages.error(request, "확정된 예약이 아니므로 입장 처리할 수 없습니다.")
        return redirect("reservation_verify", token=token)
    return render(request, "reservations/verify.html", {"reservation": reservation})