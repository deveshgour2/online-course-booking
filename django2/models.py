from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class CourseUserProfile(models.Model):
    class Role(models.TextChoices):
        STUDENT = "student", "Student"
        ADMIN = "admin", "Admin"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="course_profile",
    )
    name = models.CharField(max_length=150)
    email = models.EmailField(unique=True)
    mobile = models.CharField(max_length=20)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)

    class Meta:
        db_table = "coursedb"

    def __str__(self):
        return self.email

class mstcourse(models.Model):
    courseid = models.AutoField(primary_key=True)
    course_name = models.CharField(max_length=100)
    duration = models.CharField(max_length=50)
    fees = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    courseimage = models.ImageField(upload_to="courses/", max_length=255)
    course_description = models.CharField(max_length=500)

    class Meta:
        db_table = "mstcourse"

    def __str__(self):
        return self.course_name


class batch(models.Model):
    batchno = models.AutoField(primary_key=True)
    courseid = models.ForeignKey(mstcourse, on_delete=models.CASCADE)
    batchtitle = models.CharField(max_length=100)
    startdate = models.DateField()
    batchtime = models.CharField(max_length=50)
    status = models.CharField(max_length=25)