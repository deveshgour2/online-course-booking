from io import BytesIO
from tempfile import TemporaryDirectory

from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import CourseUserProfile, mstcourse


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

    def test_registration_accepts_admin_without_invite_code(self):
        response = self.client.post(
            "/register/",
            {
                "name": "Test Admin",
                "email": "admin-signup@example.com",
                "mobile": "1234567890",
                "password": "CoursedbTest!2026",
                "role": CourseUserProfile.Role.ADMIN,
            },
        )

        self.assertRedirects(response, "/login/")
        profile = CourseUserProfile.objects.get(email="admin-signup@example.com")
        self.assertEqual(profile.role, CourseUserProfile.Role.ADMIN)

    def test_registration_form_does_not_ask_for_admin_invite_code(self):
        response = self.client.get("/register/")

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "admin_code")
        self.assertNotContains(response, "Admin invite code")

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

    def test_admin_login_redirects_to_admin_home(self):
        user = get_user_model().objects.create_user(
            username="admin@example.com",
            email="admin@example.com",
            password="CoursedbTest!2026",
        )
        CourseUserProfile.objects.create(
            user=user,
            name="Test Admin",
            email="admin@example.com",
            mobile="1234567890",
            role=CourseUserProfile.Role.ADMIN,
        )

        response = self.client.post(
            "/login/",
            {"email": "admin@example.com", "password": "CoursedbTest!2026"},
        )

        self.assertRedirects(response, "/adminhome/")

    def test_admin_home_requires_admin_role(self):
        user = get_user_model().objects.create_user(
            username="student@example.com",
            email="student@example.com",
            password="CoursedbTest!2026",
        )
        CourseUserProfile.objects.create(
            user=user,
            name="Test Student",
            email="student@example.com",
            mobile="1234567890",
            role=CourseUserProfile.Role.STUDENT,
        )
        self.client.force_login(user)

        response = self.client.get("/adminhome/")

        self.assertEqual(response.status_code, 403)


class CourseManagementViewTests(TestCase):
    def setUp(self):
        self.media_directory = TemporaryDirectory()
        self.addCleanup(self.media_directory.cleanup)
        media_settings = override_settings(MEDIA_ROOT=self.media_directory.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)

        user = get_user_model().objects.create_user(
            username="course-admin@example.com",
            email="course-admin@example.com",
            password="CoursedbTest!2026",
        )
        CourseUserProfile.objects.create(
            user=user,
            name="Course Admin",
            email="course-admin@example.com",
            mobile="1234567890",
            role=CourseUserProfile.Role.ADMIN,
        )
        self.client.force_login(user)

    def create_course_image(self):
        image_buffer = BytesIO()
        Image.new("RGB", (1, 1), color="blue").save(image_buffer, format="PNG")
        return SimpleUploadedFile(
            "python-course.png",
            image_buffer.getvalue(),
            content_type="image/png",
        )

    def test_admin_can_add_course_with_image(self):
        response = self.client.post(
            reverse("course"),
            {
                "course_name": "Python Basics",
                "duration": "8 weeks",
                "course_fee": "99.50",
                "course_description": "An introduction to Python.",
                "course_image": self.create_course_image(),
            },
        )

        self.assertRedirects(response, reverse("course"))
        course = mstcourse.objects.get(course_name="Python Basics")
        self.assertEqual(str(course.fees), "99.50")
        self.assertTrue(course.courseimage.storage.exists(course.courseimage.name))

    def test_admin_home_add_course_link_uses_course_route(self):
        response = self.client.get(reverse("admin_home"))

        self.assertContains(response, f'href="{reverse("course")}"')

    def test_course_page_rejects_non_admin_users(self):
        student = get_user_model().objects.create_user(
            username="course-student@example.com",
            email="course-student@example.com",
            password="CoursedbTest!2026",
        )
        CourseUserProfile.objects.create(
            user=student,
            name="Course Student",
            email="course-student@example.com",
            mobile="1234567890",
            role=CourseUserProfile.Role.STUDENT,
        )
        self.client.force_login(student)

        response = self.client.get(reverse("course"))

        self.assertEqual(response.status_code, 403)

    def test_course_cannot_be_added_with_negative_fee(self):
        response = self.client.post(
            reverse("course"),
            {
                "course_name": "Invalid Course",
                "duration": "8 weeks",
                "course_fee": "-1",
                "course_description": "This course should not be saved.",
                "course_image": self.create_course_image(),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(mstcourse.objects.filter(course_name="Invalid Course").exists())
