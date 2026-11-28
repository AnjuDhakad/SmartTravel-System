from django.contrib.auth import get_user_model
from django.test import TestCase


class AuthenticationNavigationTests(TestCase):
    def test_home_shows_login_links_for_anonymous_users(self):
        response = self.client.get("/")

        self.assertContains(response, 'href="/login/"')
        self.assertContains(response, 'href="/signup/"')
        self.assertNotContains(response, 'href="/logout/"')

    def test_authenticated_user_can_find_logout(self):
        user = get_user_model().objects.create_user(
            username="traveler",
            password="test-password-123",
        )
        self.client.force_login(user)

        home_response = self.client.get("/")
        dashboard_response = self.client.get("/dashboard/")

        self.assertContains(home_response, 'href="/logout/"')
        self.assertContains(home_response, 'href="/dashboard/"')
        self.assertNotContains(home_response, 'href="/login/"')
        self.assertContains(dashboard_response, 'href="/logout/"')

    def test_authenticated_user_can_open_signup_form(self):
        user = get_user_model().objects.create_user(
            username="existing-traveler",
            password="test-password-123",
        )
        self.client.force_login(user)

        response = self.client.get("/signup/")

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "signup.html")

    def test_successful_signup_ends_existing_session_before_login_redirect(self):
        user = get_user_model().objects.create_user(
            username="existing-traveler",
            password="test-password-123",
        )
        self.client.force_login(user)

        response = self.client.post(
            "/signup/",
            {
                "name": "New Traveler",
                "username": "new-traveler",
                "email": "new@example.com",
                "password": "valid-password-123",
                "confirm_password": "valid-password-123",
            },
            follow=True,
        )

        self.assertEqual(response.redirect_chain[-1][0], "/login/")
        self.assertFalse(response.context["user"].is_authenticated)

