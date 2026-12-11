from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods
from django.core.files.storage import FileSystemStorage


from .models import CourseUserProfile, batch, mstcourse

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
            except ValidationError as error:
                for message in error.messages:
                    messages.error(request, message)
            else:
                if get_user_model().objects.filter(email__iexact=email).exists():
                    messages.error(request, "An account with this email already exists.")
                elif len(name) > 150 or len(mobile) > 20:
                    messages.error(request, "Please check the name and mobile number lengths.")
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