from datetime import date

from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import RegexValidator, validate_email
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_http_methods


from .models import CourseUserProfile, batch, mstcourse

validate_mobile = RegexValidator(
    regex=r"^(?=.*\d)[0-9+\s().-]{7,20}$",
    message="Enter a valid phone number using 7 to 20 digits or phone punctuation.",
)

PUBLIC_PATHS = {
    "/",
    "/register/",
    "/login/",
    "/about/",
    "/contact/",
    "/courses/",
    "/logout/",
}


def sessiocheck_middleware(get_response):
    def middleware(request):
        path = request.path_info
        is_exempt_path = path in PUBLIC_PATHS or path.startswith(
            ("/admin/", "/media/", "/static/")
        )
        if not is_exempt_path and not request.user.is_authenticated:
            return redirect("login")
        return get_response(request)

    return middleware


def home(request):
    return render(request,"masterpage.html")

@require_http_methods(["GET", "POST"])
def register(request):
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        email = request.POST.get("email", "").strip().lower()
        mobile = request.POST.get("mobile", "").strip()
        password = request.POST.get("password", "")
        role = request.POST.get("role", CourseUserProfile.Role.STUDENT).strip()

        if role not in (CourseUserProfile.Role.STUDENT, CourseUserProfile.Role.ADMIN):
            messages.error(request, "Please choose a valid registration role.")
        elif not all((name, email, mobile, password)):
            messages.error(request, "Please complete all registration fields.")
        else:
            try:
                validate_email(email)
                validate_mobile(mobile)
            except ValidationError as error:
                for message in error.messages:
                    messages.error(request, message)
            else:
                if get_user_model().objects.filter(email__iexact=email).exists():
                    messages.error(request, "An account with this email already exists.")
                elif len(name) < 2 or len(name) > 150 or len(email) > 254 or len(mobile) > 20:
                    messages.error(request, "Please check the name, email and mobile number lengths.")
                else:
                    User = get_user_model()
                    user = User(username=email, email=email, first_name=name)
                    try:
                        validate_password(password, user)
                    except ValidationError as error:
                        for message in error.messages:
                            messages.error(request, message)
                    else:
                        with transaction.atomic():
                            user.set_password(password)
                            user.save()
                            CourseUserProfile.objects.create(
                                user=user,
                                name=name,
                                email=email,
                                mobile=mobile,
                                role=role,
                            )
                        messages.success(request, "Your account has been created. Please log in.")
                        return redirect("login")

    return render(request, "register.html")


@require_http_methods(["GET", "POST"])
def user_login(request):
    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")
        user = authenticate(request, username=email, password=password)
        if user is not None:
            login(request, user)
            if CourseUserProfile.objects.filter(
                user=user,
                role=CourseUserProfile.Role.ADMIN,
            ).exists():
                return redirect("admin_home")
            return redirect("/")
        messages.error(request, "Invalid email or password.")

    return render(request, "login.html")


@login_required(login_url="login")
def admin_home(request):
    if not CourseUserProfile.objects.filter(
        user=request.user,
        role=CourseUserProfile.Role.ADMIN,
    ).exists():
        raise PermissionDenied

    return render(
        request,
        "adminhome.html",
        {
            "student_count": CourseUserProfile.objects.filter(
                role=CourseUserProfile.Role.STUDENT
            ).count(),
            "admin_count": CourseUserProfile.objects.filter(
                role=CourseUserProfile.Role.ADMIN
            ).count(),
            "total_count": CourseUserProfile.objects.count(),
        },
    )

def adminhome(request):
    #for fetch session data
    role = request.session.get('role')
    return render(request,"adminhome.html", {"role": role})

@require_http_methods(["GET", "POST"])
def logout1(request):
    logout(request)
    return redirect("home")


@login_required(login_url="login")
@require_http_methods(["GET", "POST"])
def course(request):
    if not CourseUserProfile.objects.filter(
        user=request.user,
        role=CourseUserProfile.Role.ADMIN,
    ).exists():
        raise PermissionDenied

    if request.method == "POST":
        new_course = mstcourse(
            course_name=request.POST.get("course_name", "").strip(),
            duration=request.POST.get("duration", "").strip(),
            fees=request.POST.get("course_fee", "").strip(),
            courseimage=request.FILES.get("course_image"),
            course_description=request.POST.get("course_description", "").strip(),
        )
        try:
            new_course.full_clean()
        except ValidationError as error:
            for field_errors in error.message_dict.values():
                for message in field_errors:
                    messages.error(request, message)
        else:
            if mstcourse.objects.filter(
                course_name__iexact=new_course.course_name
            ).exists():
                messages.error(request, "A course with this name already exists.")
            else:
                new_course.save()
                messages.success(request, "Course added successfully.")
                return redirect("course")

    return render(request, "course.html")


@login_required(login_url="login")
@require_http_methods(["GET", "POST"])
def add_batch(request):
    if not CourseUserProfile.objects.filter(
        user=request.user,
        role=CourseUserProfile.Role.ADMIN,
    ).exists():
        raise PermissionDenied

    courses = mstcourse.objects.order_by("course_name")
    if request.method == "POST":
        new_batch = batch(
            courseid_id=request.POST.get("courseid", "").strip(),
            batchtitle=request.POST.get("batchtitle", "").strip(),
            startdate=request.POST.get("startdate", "").strip(),
            batchtime=request.POST.get("batchtime", "").strip(),
            status=request.POST.get("status", "").strip(),
        )
        try:
            new_batch.full_clean()
        except ValidationError as error:
            for field_errors in error.message_dict.values():
                for message in field_errors:
                    messages.error(request, message)
        else:
            new_batch.save()
            messages.success(request, "Batch added successfully.")
            return redirect("add_batch")

    return render(request, "addbatch.html", {"courses": courses})


def about(request):

    return render(request,"about.html")


def contact(request):
    return render(request,"contact.html")


@login_required(login_url="login")
def studentlist(request):
    if not CourseUserProfile.objects.filter(
        user=request.user,
        role=CourseUserProfile.Role.ADMIN,
    ).exists():
        raise PermissionDenied

    result = CourseUserProfile.objects.filter(
        role=CourseUserProfile.Role.STUDENT
    ).order_by("id")
    return render(
        request,
        "studentlist.html",
        {"result": result, "role": CourseUserProfile.Role.ADMIN.label},
    )


def courselist(request):
    courses = mstcourse.objects.order_by("course_name")
    return render(request, "courselist.html", {"courses": courses})


@login_required(login_url="login")
def admin_courselist(request):
    if not CourseUserProfile.objects.filter(
        user=request.user,
        role=CourseUserProfile.Role.ADMIN,
    ).exists():
        raise PermissionDenied

    courses = mstcourse.objects.order_by("courseid")
    return render(request, "admincourselist.html", {"courses": courses})


@require_http_methods(["GET", "POST"])
def admission(request):
    courses = mstcourse.objects.order_by("course_name")

    if request.method == "POST":
        full_name = request.POST.get("full_name", "").strip()
        email = request.POST.get("email", "").strip()
        mobile = request.POST.get("mobile", "").strip()
        date_input = request.POST.get("date_of_birth", "").strip()
        try:
            date_of_birth = parse_date(date_input)
        except ValueError:
            date_of_birth = None
        gender = request.POST.get("gender", "").strip()
        course_id = request.POST.get("course", "").strip()
        address = request.POST.get("address", "").strip()
        education = request.POST.get("education", "").strip()
        required_fields = (
            full_name,
            email,
            mobile,
            date_input,
            gender,
            course_id,
            address,
        )
        errors = []

        if not all(required_fields):
            errors.append("Please complete all required fields.")
        if len(full_name) < 2 or len(full_name) > 150 or len(email) > 254 or len(mobile) > 20:
            errors.append("Please check the name, email and mobile number lengths.")
        if len(address) > 500 or len(education) > 150:
            errors.append("Please check the address and qualification lengths.")

        try:
            validate_email(email)
        except ValidationError:
            errors.append("Please enter a valid email address.")
        try:
            validate_mobile(mobile)
        except ValidationError as error:
            errors.extend(error.messages)

        if not date_of_birth:
            errors.append("Please enter a valid date of birth.")
        elif date_of_birth > date.today():
            errors.append("Date of birth cannot be in the future.")

        if gender not in ("Male", "Female", "Other"):
            errors.append("Please select a valid gender.")

        try:
            selected_course_id = int(course_id)
        except (TypeError, ValueError):
            errors.append("Please select a valid course.")
        else:
            if not mstcourse.objects.filter(courseid=selected_course_id).exists():
                errors.append("Please select a valid course.")

        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            messages.success(
                request,
                "Your admission application has been submitted successfully.",
            )
            return redirect("admission")

    return render(
        request,
        "admission.html",
        {
            "courses": courses,
            "selected_course": request.POST.get("course") or request.GET.get("course"),
            "today": date.today(),
        },
    )


@login_required(login_url="login")
@require_http_methods(["GET", "POST"])
def updateprofile(request):
    profile = CourseUserProfile.objects.filter(user=request.user).first()

    if profile is None:
        profile = CourseUserProfile(
            user=request.user,
            name=request.user.get_full_name() or request.user.first_name,
            email=request.user.email,
            mobile="",
            role=CourseUserProfile.Role.STUDENT,
        )

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        mobile = request.POST.get("mobile", "").strip()
        new_password = request.POST.get("new_password", "")
        confirm_password = request.POST.get("confirm_password", "")

        if not all((name, mobile)):
            messages.error(request, "Please complete name and mobile number.")
        elif len(name) < 2 or len(name) > 150 or len(mobile) > 20:
            messages.error(request, "Please check the name and mobile number lengths.")
        else:
            try:
                validate_mobile(mobile)
            except ValidationError as error:
                for message in error.messages:
                    messages.error(request, message)
            else:
                if new_password != confirm_password:
                    messages.error(request, "New password and confirmation do not match.")
                else:
                    password_errors = []
                    if new_password:
                        try:
                            validate_password(new_password, request.user)
                        except ValidationError as error:
                            password_errors.extend(error.messages)

                    if password_errors:
                        for message in password_errors:
                            messages.error(request, message)
                    else:
                        with transaction.atomic():
                            profile.name = name
                            profile.mobile = mobile
                            profile.save()

                            request.user.first_name = name
                            if new_password:
                                request.user.set_password(new_password)
                            request.user.save(
                                update_fields=["first_name", "password"]
                                if new_password
                                else ["first_name"]
                            )

                        if new_password:
                            login(request, request.user)
                        messages.success(request, "Your profile has been updated successfully.")
                        return redirect("updateprofile")

    return render(
        request,
        "updateprofile.html",
        {"profile": profile},
    )



def courselist(request):
    courses = mstcourse.objects.order_by("course_name")
    return render(request, "courselist.html", {"courses": courses})
