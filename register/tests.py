from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class ProfilePageTests(TestCase):
    def setUp(self):
        self.member = get_user_model().objects.create_user(
            username="member",
            password="test-password-123",
            email="member@example.com",
        )

    def test_login_redirect_destination_is_available(self):
        response = self.client.post(reverse("login"), {
            "username": "member",
            "password": "test-password-123",
        })

        self.assertRedirects(response, reverse("profile"))
        self.assertEqual(self.client.get(reverse("profile")).status_code, 200)

    def test_profile_requires_login(self):
        response = self.client.get(reverse("profile"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('profile')}",
        )

    def test_profile_shows_staff_links_only_to_staff(self):
        self.client.force_login(self.member)
        member_response = self.client.get(reverse("profile"))
        self.assertContains(member_response, "내 예약")
        self.assertNotContains(member_response, "Django 관리자")

        staff = get_user_model().objects.create_user(
            username="staff",
            password="test-password-123",
            is_staff=True,
        )
        self.client.force_login(staff)
        staff_response = self.client.get(reverse("profile"))
        self.assertContains(staff_response, "Django 관리자")
