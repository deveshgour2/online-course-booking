from django.contrib import admin

from .models import CourseUserProfile


@admin.register(CourseUserProfile)
class CourseUserProfileAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "mobile", "role")
    list_filter = ("role",)
    search_fields = ("name", "email", "mobile")
