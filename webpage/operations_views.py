from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.admin.views.decorators import staff_member_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from pathlib import PurePosixPath

from gallery.models import GalleryPost
from guestbook.models import GuestbookEntry
from .forms import (
    EventManagementForm,
    GalleryPostManagementForm,
    GuestbookEntryManagementForm,
    PopupNoticeManagementForm,
)
from .models import Event, PopupNotice, Program, Reservation


CONTENT_TYPES = {
    "notices": {
        "model": PopupNotice,
        "form": PopupNoticeManagementForm,
        "title": "팝업 공지",
        "singular": "공지",
        "order_by": ("-updated_at",),
        "search": ("title", "content"),
    },
    "events": {
        "model": Event,
        "form": EventManagementForm,
        "title": "캘린더 일정",
        "singular": "일정",
        "order_by": ("start",),
        "search": ("title", "description"),
    },
    "gallery": {
        "model": GalleryPost,
        "form": GalleryPostManagementForm,
        "title": "갤러리",
        "singular": "게시물",
        "order_by": ("-created_at",),
        "search": ("content", "tags"),
    },
    "guestbook": {
        "model": GuestbookEntry,
        "form": GuestbookEntryManagementForm,
        "title": "방명록",
        "singular": "글",
        "order_by": ("-created_at",),
        "search": ("nickname", "title", "content"),
    },
}

IMAGE_CONTENT_TYPES = {
    ".gif": "image/gif",
    ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def _content_config(kind):
    try:
        return CONTENT_TYPES[kind]
    except KeyError as error:
        raise Http404("관리 항목을 찾을 수 없습니다.") from error


def _content_summary(kind, obj):
    if kind == "notices":
        state = "게시 중" if obj.is_active else "비활성"
        return f"{state} · {obj.updated_at:%Y.%m.%d}"
    if kind == "events":
        return f"{obj.start:%Y.%m.%d %H:%M} – {obj.end:%H:%M}"
    if kind == "gallery":
        return f"태그: {obj.tags or '없음'} · {obj.created_at:%Y.%m.%d}"
    return f"{obj.nickname} · {obj.created_at:%Y.%m.%d %H:%M}"


def _content_label(kind, obj):
    if kind == "gallery":
        return f"갤러리 게시물 #{obj.pk}"
    return obj.title


def _image_url(kind, obj):
    if kind == "gallery" and obj.image:
        return reverse("gallery_post_image", args=[obj.pk])
    if kind == "notices" and obj.image:
        return reverse("popup_notice_image", args=[obj.pk])
    return ""


def _popup_notice_image_url(notice):
    if notice.image:
        return reverse("popup_notice_image", args=[notice.pk])
    return notice.image_url


@staff_member_required(login_url="login")
def operations_dashboard(request):
    user_model = get_user_model()
    context = {
        "pending_reservations": Reservation.objects.filter(
            status=Reservation.Status.PENDING
        ).count(),
        "active_programs": Program.objects.filter(
            reservation_open=True,
        ).filter(
            Q(reservation_deadline__isnull=True)
            | Q(reservation_deadline__gte=timezone.now())
        ).count(),
        "member_count": user_model.objects.filter(is_active=True).count(),
        "active_notices": PopupNotice.objects.filter(is_active=True).count(),
        "event_count": Event.objects.count(),
        "gallery_count": GalleryPost.objects.count(),
        "guestbook_count": GuestbookEntry.objects.count(),
    }
    return render(request, "operations/dashboard.html", context)


@staff_member_required(login_url="login")
def operations_members(request):
    query = request.GET.get("q", "").strip()
    users = get_user_model().objects.all().order_by("username")
    if query:
        users = users.filter(
            Q(username__icontains=query)
            | Q(email__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
        )
    page_obj = Paginator(users, 25).get_page(request.GET.get("page"))
    return render(request, "operations/members.html", {
        "page_obj": page_obj,
        "query": query,
        "can_manage_members": request.user.is_superuser,
    })


@staff_member_required(login_url="login")
@require_POST
def operations_member_action(request, user_id):
    if not request.user.is_superuser:
        return HttpResponseForbidden("회원 권한 변경은 최고 관리자만 할 수 있습니다.")

    target = get_object_or_404(get_user_model(), pk=user_id)
    if target.pk == request.user.pk or target.is_superuser:
        messages.error(request, "본인 또는 최고 관리자 계정의 상태는 이 화면에서 변경할 수 없습니다.")
        return redirect("operations_members")

    action = request.POST.get("action")
    if action == "toggle_active":
        target.is_active = not target.is_active
        target.save(update_fields=["is_active"])
        messages.success(
            request,
            f"{target.username} 계정을 {'활성화' if target.is_active else '비활성화'}했습니다.",
        )
    elif action == "toggle_staff":
        target.is_staff = not target.is_staff
        target.save(update_fields=["is_staff"])
        messages.success(
            request,
            f"{target.username} 운영진 권한을 {'부여' if target.is_staff else '해제'}했습니다.",
        )
    else:
        messages.error(request, "지원하지 않는 회원 관리 작업입니다.")
    return redirect("operations_members")


@staff_member_required(login_url="login")
def operations_content_list(request, kind):
    config = _content_config(kind)
    query = request.GET.get("q", "").strip()
    queryset = config["model"].objects.all()
    if query:
        search_filter = Q()
        for field in config["search"]:
            search_filter |= Q(**{f"{field}__icontains": query})
        queryset = queryset.filter(search_filter)
    page_obj = Paginator(queryset.order_by(*config["order_by"]), 25).get_page(
        request.GET.get("page")
    )
    items = [
        {
            "object": obj,
            "label": _content_label(kind, obj),
            "summary": _content_summary(kind, obj),
            "edit_url": reverse(
                "operations_content_edit", kwargs={"kind": kind, "object_id": obj.pk}
            ),
            "delete_url": reverse(
                "operations_content_delete", kwargs={"kind": kind, "object_id": obj.pk}
            ),
            "image_url": _image_url(kind, obj),
        }
        for obj in page_obj.object_list
    ]
    return render(request, "operations/content_list.html", {
        "kind": kind,
        "title": config["title"],
        "singular": config["singular"],
        "items": items,
        "page_obj": page_obj,
        "query": query,
    })


@staff_member_required(login_url="login")
def operations_content_form(request, kind, object_id=None):
    config = _content_config(kind)
    instance = (
        get_object_or_404(config["model"], pk=object_id)
        if object_id is not None
        else None
    )
    form_class = config["form"]
    if request.method == "POST":
        form = form_class(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            previous_image_name = (
                instance.image.name
                if instance is not None and kind in ("gallery", "notices") and instance.image
                else None
            )
            saved_object = form.save()
            if (
                previous_image_name
                and previous_image_name != saved_object.image.name
            ):
                saved_object.image.storage.delete(previous_image_name)
            messages.success(request, f"{config['singular']}을(를) 저장했습니다.")
            return redirect("operations_content_list", kind=kind)
    else:
        form = form_class(instance=instance)

    return render(request, "operations/content_form.html", {
        "kind": kind,
        "title": config["title"],
        "singular": config["singular"],
        "form": form,
        "object": instance,
        "image_url": _image_url(kind, instance) if instance else "",
        "is_edit": instance is not None,
    })


@staff_member_required(login_url="login")
def operations_content_delete(request, kind, object_id):
    config = _content_config(kind)
    obj = get_object_or_404(config["model"], pk=object_id)
    if request.method == "POST":
        image = obj.image if kind in ("gallery", "notices") else None
        obj.delete()
        if image:
            image.delete(save=False)
        messages.success(request, f"{config['singular']}을(를) 삭제했습니다.")
        return redirect("operations_content_list", kind=kind)

    return render(request, "operations/content_delete.html", {
        "kind": kind,
        "title": config["title"],
        "object": obj,
        "image_url": _image_url(kind, obj),
    })


def popup_notice_image(request, notice_id):
    notice = get_object_or_404(PopupNotice, pk=notice_id)
    if not notice.image:
        raise Http404("공지 이미지를 찾을 수 없습니다.")

    content_type = IMAGE_CONTENT_TYPES.get(
        PurePosixPath(notice.image.name).suffix.lower()
    )
    if content_type is None:
        raise Http404("지원하지 않는 이미지 형식입니다.")

    try:
        image_file = notice.image.open("rb")
    except FileNotFoundError as error:
        raise Http404("공지 이미지 파일을 찾을 수 없습니다.") from error

    response = FileResponse(image_file, content_type=content_type)
    response["X-Content-Type-Options"] = "nosniff"
    return response
