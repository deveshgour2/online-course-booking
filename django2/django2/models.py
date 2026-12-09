from django.conf import settings
from django.db import models


class CourseUserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="course_profile",
    )
    name = models.CharField(max_length=150)
    email = models.EmailField(unique=True)
    mobile = models.CharField(max_length=20)
    role = models.CharField(max_length=20, default="student")

    class Meta:
        db_table = "coursedb"

    def __str__(self):
        return self.email
