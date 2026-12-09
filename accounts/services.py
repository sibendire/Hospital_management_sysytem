
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import (
    Department,
    StaffProfile,
    DepartmentAssignment,
)


@transaction.atomic
def create_staff_account(form, assigned_by):
    """
    Create a Django user, staff profile and initial
    department assignment as one atomic operation.

    The supplied form must be a valid StaffRegistrationForm.
    """

    if not form.is_valid():
        raise ValidationError(
            "Cannot create staff from an invalid form."
        )

    user = form.save(commit=False)
    user.is_active = True
    user.save()

    profile = StaffProfile(
        user=user,
        employee_number=form.cleaned_data.get("employee_number"),
        phone_number=form.cleaned_data.get("phone_number", ""),
        job_title=form.cleaned_data.get("job_title", ""),
        is_active=True,
    )

    profile.full_clean()
    profile.save()

    department = form.cleaned_data["department"]
    role = form.cleaned_data["role"]

    create_or_update_assignment(
        staff_profile=profile,
        department=department,
        role=role,
        assigned_by=assigned_by,
    )

    return profile


@transaction.atomic
def create_or_update_assignment(
    staff_profile,
    department,
    role,
    assigned_by,
):
    """
    Create a new assignment or reactivate/update an
    existing staff-department assignment.

    DepartmentAssignment has a unique constraint on
    staff + department, so duplicate rows are not created.
    """

    if not staff_profile.is_active:
        raise ValidationError(
            "Cannot assign a deactivated staff profile."
        )

    if not staff_profile.user.is_active:
        raise ValidationError(
            "Cannot assign an inactive user account."
        )

    department = Department.objects.select_for_update().get(
        pk=department.pk
    )

    if not department.is_active:
        raise ValidationError(
            "Cannot assign staff to an inactive department."
        )

    assignment, created = (
        DepartmentAssignment.objects.select_for_update()
        .get_or_create(
            staff=staff_profile,
            department=department,
            defaults={
                "role": role,
                "is_active": True,
                "assigned_by": assigned_by,
            },
        )
    )

    if not created:
        assignment.role = role
        assignment.is_active = True
        assignment.assigned_by = assigned_by

    assignment.full_clean()

    assignment.save()

    # Preserve the existing department-group integration
    # for notification routing.
    #
    # IMPORTANT:
    # Group membership is NOT authorization.
    # Protected views must check DepartmentAssignment
    # and Django permissions independently.

    group_name = department.code.strip().upper()

    group, _ = Group.objects.get_or_create(
        name=group_name
    )

    staff_profile.user.groups.add(group)

    return assignment


@transaction.atomic
def deactivate_assignment(assignment, changed_by=None):
    """
    Deactivate an assignment without deleting its history.

    We intentionally do not remove the user from Django Groups
    here because those groups may also be used elsewhere.

    Notification recipient selection must independently check
    active DepartmentAssignment records.
    """

    assignment = (
        DepartmentAssignment.objects
        .select_for_update()
        .get(pk=assignment.pk)
    )

    if not assignment.is_active:
        return assignment

    assignment.is_active = False

    assignment.save(
        update_fields=[
            "is_active",
            "updated_at",
        ]
    )

    return assignment


@transaction.atomic
def set_staff_status(staff_profile, is_active):
    """
    Activate or deactivate a staff profile and its
    corresponding Django user account together.

    An account cannot be activated without at least one
    active department assignment.
    """

    staff_profile = (
        StaffProfile.objects
        .select_for_update()
        .select_related("user")
        .get(pk=staff_profile.pk)
    )

    user = staff_profile.user

    if is_active:
        has_assignment = DepartmentAssignment.objects.filter(
            staff=staff_profile,
            is_active=True,
            department__is_active=True,
        ).exists()

        if not has_assignment:
            raise ValidationError(
                "Assign the staff member to an active department "
                "before activating the account."
            )

    user.is_active = is_active
    user.save(update_fields=["is_active"])

    staff_profile.is_active = is_active
    staff_profile.save(
        update_fields=[
            "is_active",
            "updated_at",
        ]
    )

    return staff_profile


def get_staff_departments(staff_profile):
    return (
        DepartmentAssignment.objects
        .filter(
            staff=staff_profile,
            is_active=True,
            department__is_active=True,
        )
        .select_related("department")
        .order_by("department__name")
    )
@transaction.atomic
def create_department(form):

    if not form.is_valid():
        raise ValidationError(
            "Cannot create a department from an invalid form."
        )

    department = form.save(commit=False)

    department.full_clean()
    department.save()

    # Create the corresponding Django group for existing
    # department notification-routing integration.
    Group.objects.get_or_create(
        name=department.code.strip().upper()
    )

    return department


@transaction.atomic
def update_department(department, form):

    if not form.is_valid():
        raise ValidationError(
            "Cannot update a department using an invalid form."
        )

    department = (
        Department.objects
        .select_for_update()
        .get(pk=department.pk)
    )

    updated_department = form.save(commit=False)

    # Department codes remain immutable after creation.
    updated_department.code = department.code

    updated_department.full_clean()
    updated_department.save()

    return updated_department


@transaction.atomic
def set_department_status(department, is_active):

    department = (
        Department.objects
        .select_for_update()
        .get(pk=department.pk)
    )

    if department.is_active == is_active:
        return department

    department.is_active = is_active
    department.full_clean()

    department.save(
        update_fields=[
            "is_active",
            "updated_at",
        ]
    )

    if not is_active:
        DepartmentAssignment.objects.filter(
            department=department,
            is_active=True,
        ).update(
            is_active=False,
            updated_at=timezone.now(),
        )

    return department