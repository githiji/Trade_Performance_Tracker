from decimal import Decimal

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from trading.models import UserProfile


class ProfileViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="trader",
            email="old@example.com",
            password="testpass123",
        )
        self.client.force_login(self.user)

    def test_profile_view_updates_user_and_trading_profile(self):
        response = self.client.post(
            reverse("profile"),
            {
                "username": "priceaction",
                "first_name": "Pat",
                "last_name": "Trader",
                "email": "pat@example.com",
                "starting_balance": "25000.50",
            },
        )

        self.assertRedirects(response, reverse("profile"))

        self.user.refresh_from_db()
        profile = UserProfile.objects.get(user=self.user)

        self.assertEqual(self.user.username, "priceaction")
        self.assertEqual(self.user.first_name, "Pat")
        self.assertEqual(self.user.last_name, "Trader")
        self.assertEqual(self.user.email, "pat@example.com")
        self.assertEqual(profile.starting_balance, Decimal("25000.50"))

    def test_profile_view_rejects_duplicate_email(self):
        User.objects.create_user(
            username="other",
            email="pat@example.com",
            password="testpass123",
        )

        response = self.client.post(
            reverse("profile"),
            {
                "username": self.user.username,
                "first_name": "",
                "last_name": "",
                "email": "pat@example.com",
                "starting_balance": "1000",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "A user with this email already exists.")

    def test_profile_requires_login(self):
        self.client.logout()

        response = self.client.get(reverse("profile"))

        self.assertRedirects(
            response,
            f"/login?next={reverse('profile')}",
            fetch_redirect_response=False,
        )

    def test_password_change_page_renders(self):
        response = self.client.get(reverse("profile_password_change"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Change Password")

    def test_profile_view_uploads_avatar(self):
        image_data = (
            b'\x47\x49\x46\x38\x39\x61\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00'
            b'\xff\xff\xff\x21\xf9\x04\x01\x00\x00\x00\x00\x2c\x00\x00\x00\x00'
            b'\x01\x00\x01\x00\x00\x02\x02\x44\x01\x00\x3b'
        )
        avatar = SimpleUploadedFile('avatar.gif', image_data, content_type='image/gif')

        response = self.client.post(
            reverse("profile"),
            {
                "username": self.user.username,
                "first_name": "Avatar",
                "last_name": "Tester",
                "email": "trader@example.com",
                "starting_balance": "1000",
            },
            follow=True,
            files={'avatar': avatar},
        )

        self.assertRedirects(response, reverse("profile"))

        profile = UserProfile.objects.get(user=self.user)
        self.assertTrue(profile.avatar.name.startswith("avatars/"))
