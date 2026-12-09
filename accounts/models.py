
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


# Department codes and the roles allowed in those departments.
# Departments with other codes can use any role in Role.choices.
DEPARTMENT_ROLE_RULES = {
    "CONSULTATIONS": {
        "DOCTOR",
        "DEPARTMENT_HEAD",
    },
    "LABORATORY": {
        "LAB_TECHNICIAN",
        "DEPARTMENT_HEAD",
    },
    "PHARMACY": {
        "PHARMACIST",
        "DEPARTMENT_HEAD",
    },
    "BILLING": {
        "BILLING_OFFICER",
        "DEPARTMENT_HEAD",
    },
    "WARDS": {
        "WARD_NURSE",
        "NURSE",
        "DEPARTMENT_HEAD",
    },
}


class Department(models.Model):

    name = models.CharField(
        max_length=100,
        unique=True,
    )

    code = models.CharField(
        max_length=30,
        unique=True,
    )

    description = models.TextField(
        blank=True,
    )

    is_active = models.BooleanField(
        default=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        ordering = ["name"]
        verbose_name = "Department"
        verbose_name_plural = "Departments"

    def clean(self):
        super().clean()

        self.name = (self.name or "").strip()
        self.code = (self.code or "").strip().upper()

        if not self.name:
            raise ValidationError({
                "name": "Department name is required."
            })

        if not self.code:
            raise ValidationError({
                "code": "Department code is required."
            })

    def __str__(self):
        return self.name


class StaffProfile(models.Model):

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="staff_profile",
    )

    employee_number = models.CharField(
        max_length=50,
        unique=True,
        null=True,
        blank=True,
    )

    phone_number = models.CharField(
        max_length=20,
        blank=True,
    )

    job_title = models.CharField(
        max_length=100,
        blank=True,
    )

    is_active = models.BooleanField(
        default=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        ordering = ["user__username"]
        verbose_name = "Staff Profile"
        verbose_name_plural = "Staff Profiles"

    def clean(self):
        super().clean()

        self.employee_number = (
            (self.employee_number or "").strip() or None
        )

        self.phone_number = (
            self.phone_number or ""
        ).strip()

        self.job_title = (
            self.job_title or ""
        ).strip()

    @property
    def full_name(self):
        return self.user.get_full_name().strip() or self.user.get_username()

    def __str__(self):
        return self.full_name


class DepartmentAssignment(models.Model):

    class Role(models.TextChoices):
        DOCTOR = "DOCTOR", "Doctor"
        NURSE = "NURSE", "Nurse"
        PHARMACIST = "PHARMACIST", "Pharmacist"
        LAB_TECHNICIAN = (
            "LAB_TECHNICIAN",
            "Laboratory Technician",
        )
        BILLING_OFFICER = (
            "BILLING_OFFICER",
            "Billing Officer",
        )
        RECEPTIONIST = "RECEPTIONIST", "Receptionist"
        WARD_NURSE = "WARD_NURSE", "Ward Nurse"
        DEPARTMENT_HEAD = (
            "DEPARTMENT_HEAD",
            "Department Head",
        )
        RECORDS_OFFICER = (
            "RECORDS_OFFICER",
            "Medical Records Officer",
        )

    staff = models.ForeignKey(
        StaffProfile,
        on_delete=models.CASCADE,
        related_name="department_assignments",
    )

    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name="staff_assignments",
    )

    role = models.CharField(
        max_length=30,
        choices=Role.choices,
    )

    is_active = models.BooleanField(
        default=True,
    )

    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="staff_assignments_created",
    )

    assigned_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        ordering = [
            "department__name",
            "staff__user__username",
        ]

        constraints = [
            models.UniqueConstraint(
                fields=["staff", "department"],
                name="unique_staff_department_assignment",
            ),
        ]

        indexes = [
            models.Index(
                fields=["staff", "is_active"],
                name="staff_active_assignment_idx",
            ),
            models.Index(
                fields=["department", "is_active"],
                name="dept_active_assignment_idx",
            ),
        ]

        verbose_name = "Department Assignment"
        verbose_name_plural = "Department Assignments"

    def clean(self):
        super().clean()

        if not self.department_id or not self.role:
            return

        if self.is_active and not self.department.is_active:
            raise ValidationError({
                "department": (
                    "An inactive department cannot have "
                    "an active staff assignment."
                )
            })

        department_code = self.department.code.strip().upper()

        allowed_roles = DEPARTMENT_ROLE_RULES.get(
            department_code
        )

        if allowed_roles and self.role not in allowed_roles:
            raise ValidationError({
                "role": (
                    "This role is not permitted in "
                    f"the {self.department.name} department."
                )
            })

    def __str__(self):
        return (
            f"{self.staff.full_name} - "
            f"{self.department.name} - "
            f"{self.get_role_display()}"
        )
