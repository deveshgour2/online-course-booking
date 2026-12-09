from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import CourseUserProfile


class AccountViewTests(TestCase):
    def test_registration_defaults_to_student_role(self):
        response = self.client.post(
            "/register/",
            {
                "name": "Test Student",
                "email": "student@example.com",
                "mobile": "1234567890",
                "password": "CoursedbTest!2026",
            },
        )

        self.assertRedirects(response, "/login/")
        user = get_user_model().objects.get(email="student@example.com")
        profile = CourseUserProfile.objects.get(user=user)
        self.assertTrue(user.check_password("CoursedbTest!2026"))
        self.assertEqual(profile.name, "Test Student")
        self.assertEqual(profile.mobile, "1234567890")
        self.assertEqual(profile.role, CourseUserProfile.Role.STUDENT)
        self.assertEqual(CourseUserProfile._meta.db_table, "coursedb")

    def test_registration_accepts_instructor_role(self):
        response = self.client.post(
            "/register/",
            {
                "name": "Test Instructor",
                "email": "instructor@example.com",
                "mobile": "1234567890",
                "password": "CoursedbTest!2026",
                "role": CourseUserProfile.Role.INSTRUCTOR,
            },
        )

        self.assertRedirects(response, "/login/")
        profile = CourseUserProfile.objects.get(email="instructor@example.com")
        self.assertEqual(profile.role, CourseUserProfile.Role.INSTRUCTOR)

    def test_registration_rejects_admin_role(self):
        response = self.client.post(
            "/register/",
            {
                "name": "Test User",
                "email": "user@example.com",
                "mobile": "1234567890",
                "password": "CoursedbTest!2026",
                "role": CourseUserProfile.Role.ADMIN,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please choose a valid registration role.")
        self.assertFalse(get_user_model().objects.filter(email="user@example.com").exists())

    def test_login_authenticates_with_email_and_password(self):
        response = self.client.post(
            "/register/",
            {
                "name": "Test Student",
                "email": "student@example.com",
                "mobile": "1234567890",
                "password": "CoursedbTest!2026",
            },
        )

        self.assertRedirects(response, "/login/")
        response = self.client.post(
            "/login/",
            {"email": "student@example.com", "password": "CoursedbTest!2026"},
        )

        self.assertRedirects(response, "/")
        self.assertTrue(response.wsgi_request.user.is_authenticated)

    def test_login_rejects_invalid_password(self):
        response = self.client.post(
            "/register/",
            {
                "name": "Test Student",
                "email": "student@example.com",
                "mobile": "1234567890",
                "password": "CoursedbTest!2026",
            },
        )
        self.assertRedirects(response, "/login/")

        response = self.client.post(
            "/login/",
            {"email": "student@example.com", "password": "incorrect"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Invalid email or password.")
