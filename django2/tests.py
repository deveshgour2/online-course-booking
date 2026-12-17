from io import BytesIO
from tempfile import TemporaryDirectory

from PIL import Image
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponse
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from .models import CourseUserProfile, batch, mstcourse
from .views import sessiocheck_middleware


class SessionCheckMiddlewareTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.middleware = sessiocheck_middleware(lambda request: HttpResponse("ok"))

    def test_anonymous_user_can_access_public_paths(self):
        request = self.factory.get("/")
        request.user = AnonymousUser()

        response = self.middleware(request)

        self.assertEqual(response.status_code, 200)

    def test_anonymous_user_is_redirected_from_protected_paths(self):
        request = self.factory.get("/course/")
        request.user = AnonymousUser()

        response = self.middleware(request)

        self.assertRedirects(response, reverse("login"))

    def test_anonymous_user_cannot_access_admission(self):
        response = self.client.get(reverse("admission"))

        self.assertRedirects(response, reverse("login"))

        response = self.client.post(reverse("admission"), {"full_name": "Guest"})

        self.assertRedirects(response, reverse("login"))


class AccountViewTests(TestCase):
    def test_public_pages_render(self):
        for route_name in (
            "home",
            "register",
            "login",
            "about",
            "contact",
            "course_list",
        ):
            with self.subTest(page=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 200)

    def test_public_pages_use_public_navigation(self):
        response = self.client.get(reverse("register"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{reverse("course_list")}"')
        self.assertContains(response, f'href="{reverse("about")}"')
        self.assertNotContains(response, f'href="{reverse("admin_home")}"')
        self.assertContains(response, "aria-current=\"page\">Register</a>")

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

    def test_registration_rejects_invalid_mobile_number(self):
        response = self.client.post(
            reverse("register"),
            {
                "name": "Test Student",
                "email": "invalid-mobile@example.com",
                "mobile": "not-a-phone",
                "password": "CoursedbTest!2026",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter a valid phone number")
        self.assertFalse(
            get_user_model().objects.filter(email="invalid-mobile@example.com").exists()
        )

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

    def test_admin_can_view_student_list(self):
        admin = get_user_model().objects.create_user(
            username="list-admin@example.com",
            email="list-admin@example.com",
            password="CoursedbTest!2026",
        )
        CourseUserProfile.objects.create(
            user=admin,
            name="List Admin",
            email="list-admin@example.com",
            mobile="1111111111",
            role=CourseUserProfile.Role.ADMIN,
        )
        student = get_user_model().objects.create_user(
            username="listed-student@example.com",
            email="listed-student@example.com",
            password="CoursedbTest!2026",
        )
        CourseUserProfile.objects.create(
            user=student,
            name="Listed Student",
            email="listed-student@example.com",
            mobile="2222222222",
            role=CourseUserProfile.Role.STUDENT,
        )
        self.client.force_login(admin)

        response = self.client.get(reverse("student_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Listed Student")
        self.assertContains(response, "listed-student@example.com")
        self.assertContains(response, "2222222222")
        self.assertNotContains(response, "List Admin")

    def test_student_list_rejects_non_admin_users(self):
        student = get_user_model().objects.create_user(
            username="list-student@example.com",
            email="list-student@example.com",
            password="CoursedbTest!2026",
        )
        CourseUserProfile.objects.create(
            user=student,
            name="List Student",
            email="list-student@example.com",
            mobile="1234567890",
            role=CourseUserProfile.Role.STUDENT,
        )
        self.client.force_login(student)

        response = self.client.get(reverse("student_list"))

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

    def test_admin_cannot_add_duplicate_course_name(self):
        mstcourse.objects.create(
            course_name="Python Basics",
            duration="8 weeks",
            fees="99.50",
            courseimage="",
            course_description="An introduction to Python.",
        )

        response = self.client.post(
            reverse("course"),
            {
                "course_name": "python basics",
                "duration": "10 weeks",
                "course_fee": "120.00",
                "course_description": "A duplicate course.",
                "course_image": self.create_course_image(),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "A course with this name already exists.")
        self.assertEqual(
            mstcourse.objects.filter(course_name__iexact="Python Basics").count(),
            1,
        )

    def test_admin_can_add_batch_for_course(self):
        course = mstcourse.objects.create(
            course_name="Python Basics",
            duration="8 weeks",
            fees="99.50",
            courseimage="",
            course_description="Learn the fundamentals of Python.",
        )
        page_response = self.client.get(reverse("add_batch"))
        self.assertEqual(page_response.status_code, 200)
        self.assertContains(page_response, "Python Basics")
        self.assertContains(page_response, 'name="batchtitle"')
        self.assertContains(page_response, 'aria-current="page">Add batch</a>')

        response = self.client.post(
            reverse("add_batch"),
            {
                "courseid": course.courseid,
                "batchtitle": "January Cohort",
                "startdate": "2027-01-15",
                "batchtime": "10:00 AM",
                "status": "Upcoming",
            },
        )

        self.assertRedirects(response, reverse("add_batch"))
        saved_batch = batch.objects.get(batchtitle="January Cohort")
        self.assertEqual(saved_batch.courseid, course)
        self.assertEqual(saved_batch.status, "Upcoming")

    def test_batch_page_rejects_non_admin_users(self):
        student = get_user_model().objects.create_user(
            username="batch-student@example.com",
            email="batch-student@example.com",
            password="CoursedbTest!2026",
        )
        CourseUserProfile.objects.create(
            user=student,
            name="Batch Student",
            email="batch-student@example.com",
            mobile="1234567890",
            role=CourseUserProfile.Role.STUDENT,
        )
        self.client.force_login(student)

        response = self.client.get(reverse("add_batch"))

        self.assertEqual(response.status_code, 403)

    def test_admin_home_add_course_link_uses_course_route(self):
        response = self.client.get(reverse("admin_home"))

        self.assertContains(response, f'href="{reverse("course")}"')
        self.assertContains(response, f'href="{reverse("admin_course_list")}"')
        self.assertContains(response, f'href="{reverse("add_batch")}"')

    def test_admin_can_view_courses_in_table(self):
        mstcourse.objects.create(
            course_name="Python Basics",
            duration="8 weeks",
            fees="99.50",
            courseimage="",
            course_description="Learn the fundamentals of Python.",
        )

        response = self.client.get(reverse("admin_course_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Python Basics")
        self.assertContains(response, "8 weeks")
        self.assertContains(response, "99.50")
        self.assertContains(response, "Learn the fundamentals of Python.")
        self.assertContains(response, "No image")

    def test_admin_course_list_rejects_non_admin_users(self):
        student = get_user_model().objects.create_user(
            username="catalog-student@example.com",
            email="catalog-student@example.com",
            password="CoursedbTest!2026",
        )
        CourseUserProfile.objects.create(
            user=student,
            name="Catalog Student",
            email="catalog-student@example.com",
            mobile="1234567890",
            role=CourseUserProfile.Role.STUDENT,
        )
        self.client.force_login(student)

        response = self.client.get(reverse("admin_course_list"))

        self.assertEqual(response.status_code, 403)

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

    def test_profile_rejects_invalid_mobile_number(self):
        user = get_user_model().objects.create_user(
            username="profile-student@example.com",
            email="profile-student@example.com",
            password="CoursedbTest!2026",
        )
        profile = CourseUserProfile.objects.create(
            user=user,
            name="Profile Student",
            email=user.email,
            mobile="1234567890",
            role=CourseUserProfile.Role.STUDENT,
        )
        self.client.force_login(user)

        response = self.client.post(
            reverse("updateprofile"),
            {"name": "Updated Student", "mobile": "invalid"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter a valid phone number")
        profile.refresh_from_db()
        self.assertEqual(profile.name, "Profile Student")
        self.assertEqual(profile.mobile, "1234567890")


class CourseCatalogViewTests(TestCase):
    def test_course_list_shows_course_details(self):
        mstcourse.objects.create(
            course_name="Python Basics",
            duration="8 weeks",
            fees="99.50",
            courseimage="",
            course_description="Learn the fundamentals of Python.",
        )

        response = self.client.get(reverse("course_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Python Basics")
        self.assertContains(response, "Learn the fundamentals of Python.")
        self.assertContains(response, "8 weeks")
        self.assertContains(response, "99.50")
        self.assertContains(response, "Course image unavailable")

    def test_course_list_shows_empty_state(self):
        response = self.client.get(reverse("course_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No courses available yet")


class AdmissionViewTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(
            username="admission-student@example.com",
            email="admission-student@example.com",
            password="CoursedbTest!2026",
        )
        self.client.force_login(user)
        self.course = mstcourse.objects.create(
            course_name="Python Basics",
            duration="8 weeks",
            fees="99.50",
            courseimage="",
            course_description="Learn the fundamentals of Python.",
        )

    def get_application(self, **overrides):
        application = {
            "full_name": "Test Applicant",
            "email": "applicant@example.com",
            "mobile": "1234567890",
            "date_of_birth": "2000-01-15",
            "gender": "Other",
            "course": str(self.course.courseid),
            "address": "123 Example Street",
            "education": "High school",
        }
        application.update(overrides)
        return application

    def test_admission_rejects_invalid_date_gender_and_mobile(self):
        response = self.client.post(
            reverse("admission"),
            self.get_application(
                date_of_birth="2026-02-31",
                gender="invalid",
                mobile="not-a-phone",
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please enter a valid date of birth.")
        self.assertContains(response, "Please select a valid gender.")
        self.assertContains(response, "Enter a valid phone number")
        self.assertNotContains(response, "application has been submitted successfully")

    def test_admission_accepts_valid_application_details(self):
        response = self.client.post(
            reverse("admission"),
            self.get_application(),
        )

        self.assertRedirects(response, reverse("admission"))

    def test_admission_rejects_nonexistent_course(self):
        response = self.client.post(
            reverse("admission"),
            self.get_application(course="999999"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please select a valid course.")
