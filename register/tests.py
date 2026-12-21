from django.conf import settings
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


class AuthenticationFlowTests(TestCase):
    def setUp(self):
        self.username = "profile-user"
        self.password = "valid-test-password-123"
        self.user = get_user_model().objects.create_user(
            username=self.username,
            email="profile@example.com",
            password=self.password,
        )

    def test_login_redirects_to_profile_and_sets_one_day_session(self):
        self.assertEqual(settings.SESSION_COOKIE_AGE, 24 * 60 * 60)

        response = self.client.post(reverse("login"), {
            "username": self.username,
            "password": self.password,
        })

        self.assertRedirects(response, reverse("profile"))
        self.assertEqual(self.client.session.get_expiry_age(), 24 * 60 * 60)

    def test_profile_requires_login_and_displays_account_details(self):
        profile_url = reverse("profile")
        response = self.client.get(profile_url)
        self.assertRedirects(response, f"{reverse('login')}?next={profile_url}")

        self.client.force_login(self.user)
        response = self.client.get(profile_url)
        self.assertContains(response, self.username)
        self.assertContains(response, self.user.email)
        self.assertContains(response, reverse("logout"))

    def test_logout_returns_to_main_and_clears_authentication(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse("logout"))

        self.assertRedirects(response, reverse("main"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_main_page_shows_auth_links_based_on_login_state(self):
        response = self.client.get(reverse("main"))
        self.assertContains(response, reverse("login"))
        self.assertContains(response, reverse("signup"))
        self.assertNotContains(response, reverse("profile"))

        self.client.force_login(self.user)
        response = self.client.get(reverse("main"))
        self.assertContains(response, reverse("profile"))
        self.assertNotContains(response, reverse("login"))
        self.assertNotContains(response, reverse("signup"))
