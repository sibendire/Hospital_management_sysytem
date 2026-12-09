
from django.contrib import admin

from .models import (
    Department,
    StaffProfile,
    DepartmentAssignment,
)


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):

    list_display = (
        "name",
        "code",
        "is_active",
        "created_at",
    )

    list_filter = (
        "is_active",
    )

    search_fields = (
        "name",
        "code",
    )

    ordering = (
        "name",
    )


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):

    list_display = (
        "user",
        "employee_number",
        "phone_number",
        "job_title",
        "is_active",
    )

    list_filter = (
        "is_active",
    )

    search_fields = (
        "user__username",
        "user__email",
        "employee_number",
        "phone_number",
    )

    autocomplete_fields = (
        "user",
    )


@admin.register(DepartmentAssignment)
class DepartmentAssignmentAdmin(admin.ModelAdmin):

    list_display = (
        "staff",
        "department",
        "role",
        "is_active",
        "assigned_by",
        "assigned_at",
    )

    list_filter = (
        "department",
        "role",
        "is_active",
    )

    search_fields = (
        "staff__user__username",
        "staff__employee_number",
        "department__name",
    )

    autocomplete_fields = (
        "staff",
        "department",
        "assigned_by",
    )
