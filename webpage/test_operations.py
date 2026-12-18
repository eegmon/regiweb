from datetime import timedelta
from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from gallery.models import GalleryPost
from guestbook.models import GuestbookEntry
from .models import Event, PopupNotice, Program, ProgramTimeSlot, Reservation


class OperationsDashboardTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.member = user_model.objects.create_user(
            username="member",
            password="test-password-123",
        )
        self.staff = user_model.objects.create_user(
            username="staff",
            password="test-password-123",
            is_staff=True,
        )
        self.superuser = user_model.objects.create_superuser(
            username="root",
            password="test-password-123",
            email="root@example.com",
        )

    def test_dashboard_and_content_pages_require_staff(self):
        self.assertEqual(self.client.get(reverse("operations_dashboard")).status_code, 302)

        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse("operations_dashboard")).status_code, 302)

        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("operations_dashboard")).status_code, 200)
        for kind in ("notices", "events", "gallery", "guestbook"):
            with self.subTest(kind=kind):
                response = self.client.get(reverse("operations_content_list", args=[kind]))
                self.assertEqual(response.status_code, 200)

    def test_content_can_be_created_updated_and_deleted_by_staff(self):
        self.client.force_login(self.staff)
        notice_create_url = reverse("operations_content_create", args=["notices"])
        response = self.client.post(notice_create_url, {
            "title": "동아리 안내",
            "image_url": "",
            "content": "새 공지 내용",
            "is_active": "on",
            "starts_at": "",
            "ends_at": "",
        })
        self.assertRedirects(response, reverse("operations_content_list", args=["notices"]))
        notice = PopupNotice.objects.get(title="동아리 안내")

        self.client.post(
            reverse("operations_content_edit", args=["notices", notice.pk]),
            {
                "title": "수정된 안내",
                "image_url": "",
                "content": "수정된 내용",
                "is_active": "on",
                "starts_at": "",
                "ends_at": "",
            },
        )
        notice.refresh_from_db()
        self.assertEqual(notice.title, "수정된 안내")

        response = self.client.post(
            reverse("operations_content_delete", args=["notices", notice.pk])
        )
        self.assertRedirects(response, reverse("operations_content_list", args=["notices"]))
        self.assertFalse(PopupNotice.objects.filter(pk=notice.pk).exists())

    def test_notice_image_upload_is_saved_and_served_when_debug_is_off(self):
        image_buffer = BytesIO()
        Image.new("RGB", (2, 2), color="blue").save(image_buffer, format="PNG")
        image_file = SimpleUploadedFile(
            "notice.png", image_buffer.getvalue(), content_type="image/png"
        )
        self.client.force_login(self.staff)
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(
                reverse("operations_content_create", args=["notices"]),
                {
                    "title": "이미지 공지",
                    "image_url": "",
                    "image": image_file,
                    "content": "업로드된 공지 이미지",
                    "is_active": "on",
                    "starts_at": "",
                    "ends_at": "",
                },
            )
            self.assertRedirects(
                response, reverse("operations_content_list", args=["notices"])
            )
            notice = PopupNotice.objects.get(title="이미지 공지")
            self.assertTrue(notice.image.storage.exists(notice.image.name))

            with override_settings(DEBUG=False):
                image_response = self.client.get(
                    reverse("popup_notice_image", args=[notice.pk])
                )
                page_response = self.client.get(reverse("main"))

            self.assertEqual(image_response.status_code, 200)
            self.assertEqual(image_response["Content-Type"], "image/png")
            self.assertTrue(b"".join(image_response.streaming_content))
            self.assertEqual(page_response.status_code, 200)
            self.assertContains(
                page_response,
                reverse("popup_notice_image", args=[notice.pk]),
            )

    def test_event_form_rejects_end_before_start(self):
        self.client.force_login(self.staff)
        response = self.client.post(
            reverse("operations_content_create", args=["events"]),
            {
                "title": "잘못된 일정",
                "description": "",
                "start": "2026-12-20T12:00",
                "end": "2026-12-20T11:00",
                "color": "#3788d8",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].has_error("end"))
        self.assertFalse(Event.objects.filter(title="잘못된 일정").exists())

    def test_calendar_events_can_be_created(self):
        self.client.force_login(self.staff)
        starts_at = timezone.now() + timedelta(days=3)
        response = self.client.post(
            reverse("operations_content_create", args=["events"]),
            {
                "title": "동아리 발표회",
                "description": "프로젝트 발표",
                "start": starts_at.strftime("%Y-%m-%dT%H:%M"),
                "end": (starts_at + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
                "color": "#3788d8",
            },
        )

        self.assertRedirects(response, reverse("operations_content_list", args=["events"]))
        self.assertTrue(Event.objects.filter(title="동아리 발표회").exists())

    def test_gallery_posts_and_guestbook_entries_can_be_managed(self):
        self.client.force_login(self.staff)
        image = SimpleUploadedFile("club.png", b"sample image", content_type="image/png")
        response = self.client.post(
            reverse("operations_content_create", args=["gallery"]),
            {"image": image, "content": "동아리 활동", "tags": "#활동"},
        )
        self.assertRedirects(response, reverse("operations_content_list", args=["gallery"]))
        gallery_post = GalleryPost.objects.get(content="동아리 활동")
        self.assertContains(
            self.client.get(reverse("operations_content_list", args=["gallery"])),
            "동아리 활동",
        )

        entry = GuestbookEntry.objects.create(
            nickname="방문자",
            title="응원합니다",
            content="재미있는 활동이네요",
        )
        response = self.client.post(
            reverse("operations_content_edit", args=["guestbook", entry.pk]),
            {
                "nickname": "방문자",
                "title": "수정된 응원",
                "content": "계속 응원할게요",
            },
        )
        self.assertRedirects(response, reverse("operations_content_list", args=["guestbook"]))
        entry.refresh_from_db()
        self.assertEqual(entry.title, "수정된 응원")

        self.client.post(
            reverse("operations_content_delete", args=["guestbook", entry.pk])
        )
        self.assertFalse(GuestbookEntry.objects.filter(pk=entry.pk).exists())
        self.client.post(
            reverse("operations_content_delete", args=["gallery", gallery_post.pk])
        )
        self.assertFalse(GalleryPost.objects.filter(pk=gallery_post.pk).exists())

    def test_member_roles_are_only_mutable_by_superusers(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("operations_members")).status_code, 200)
        response = self.client.post(
            reverse("operations_member_action", args=[self.member.pk]),
            {"action": "toggle_staff"},
        )
        self.assertEqual(response.status_code, 403)
        self.member.refresh_from_db()
        self.assertFalse(self.member.is_staff)

        self.client.force_login(self.superuser)
        response = self.client.post(
            reverse("operations_member_action", args=[self.member.pk]),
            {"action": "toggle_staff"},
        )
        self.assertRedirects(response, reverse("operations_members"))
        self.member.refresh_from_db()
        self.assertTrue(self.member.is_staff)

        self.client.post(
            reverse("operations_member_action", args=[self.member.pk]),
            {"action": "toggle_active"},
        )
        self.member.refresh_from_db()
        self.assertFalse(self.member.is_active)

        self.client.post(
            reverse("operations_member_action", args=[self.superuser.pk]),
            {"action": "toggle_staff"},
        )
        self.superuser.refresh_from_db()
        self.assertTrue(self.superuser.is_staff)

        response = self.client.post(
            reverse("operations_member_action", args=[self.superuser.pk]),
            {"action": "toggle_active"},
        )
        self.assertRedirects(response, reverse("operations_members"))
        self.superuser.refresh_from_db()
        self.assertTrue(self.superuser.is_active)

    def test_reservation_management_and_django_admin_remain_available(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("reservation_dashboard"), {
            "action": "add_program",
            "title": "새 동아리 프로그램",
            "description": "커스텀 운영자에서 등록",
            "max_reservations": "12",
            "reservation_open": "on",
            "reservation_deadline": "",
        })
        self.assertRedirects(response, reverse("reservation_dashboard"))
        self.assertTrue(Program.objects.filter(title="새 동아리 프로그램").exists())

        program = Program.objects.create(title="워크숍")
        start = timezone.now() + timedelta(days=1)
        slot = ProgramTimeSlot.objects.create(
            program=program,
            starts_at=start,
            ends_at=start + timedelta(hours=1),
        )
        Reservation.objects.create(
            time_slot=slot,
            user=self.member,
            attendee_name="예약자",
            student_id="10001",
        )

        dashboard = self.client.get(reverse("operations_dashboard"))
        self.assertContains(dashboard, "승인 대기 예약")
        self.assertEqual(dashboard.context["pending_reservations"], 1)
        self.assertEqual(self.client.get(reverse("reservation_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)

        self.client.force_login(self.superuser)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)
