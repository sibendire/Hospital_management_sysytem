
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from .models import (
    StaffProfile,
    DepartmentAssignment,
)


def is_system_administrator(user):
    return (
        user.is_authenticated
        and user.is_active
        and user.is_superuser
    )


def can_manage_staff(user):
    """
    Staff management is restricted to superusers
    and users with the existing add_staffprofile permission.
    """

    if not user.is_authenticated or not user.is_active:
        return False

    return (
        user.is_superuser
        or user.has_perm("accounts.add_staffprofile")
    )


def get_active_staff_profile(user):
    if not user.is_authenticated or not user.is_active:
        return None

    try:
        profile = user.staff_profile
    except StaffProfile.DoesNotExist:
        return None

    if not profile.is_active:
        return None

    return profile


def get_active_assignments(user):
    """
    Return the user's active department assignments.

    Superusers are not automatically assigned to departments.
    """

    profile = get_active_staff_profile(user)

    if profile is None:
        return DepartmentAssignment.objects.none()

    return (
        DepartmentAssignment.objects
        .filter(
            staff=profile,
            is_active=True,
            department__is_active=True,
        )
        .select_related("department", "staff")
    )


def can_access_hms(user):
    """
    Determines whether an authenticated user is allowed
    into the hospital application.

    A superuser or authorized staff manager can access
    management functions.

    Ordinary hospital staff need an active profile and
    at least one active department assignment.
    """

    if not user.is_authenticated or not user.is_active:
        return False

    if user.is_superuser:
        return True

    if can_manage_staff(user):
        return True

    return get_active_assignments(user).exists()


def has_active_department(user, department_code):
    if not user.is_authenticated or not user.is_active:
        return False

    if user.is_superuser:
        return True

    if can_manage_staff(user):
        return True

    return get_active_assignments(user).filter(
        department__code__iexact=department_code.strip()
    ).exists()


def has_department_role(user, department_code, role):
    if not user.is_authenticated or not user.is_active:
        return False

    if user.is_superuser:
        return True

    if can_manage_staff(user):
        return True

    return get_active_assignments(user).filter(
        department__code__iexact=department_code.strip(),
        role=role,
    ).exists()


def has_django_permission(user, permission):
    """
    permission example:
        patients.view_patient
        pharmacy.add_pharmacysale

    Django permissions should be assigned deliberately.
    Department membership alone does not grant these permissions.
    """

    if not user.is_authenticated or not user.is_active:
        return False

    if user.is_superuser:
        return True

    return user.has_perm(permission)


def require_hms_access(view_func):
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):

        if not can_access_hms(request.user):
            raise PermissionDenied(
                "Your account does not have active hospital access."
            )

        return view_func(request, *args, **kwargs)

    return wrapper


def staff_manager_required(view_func):
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):

        if not can_manage_staff(request.user):
            raise PermissionDenied(
                "You are not authorized to manage staff accounts."
            )

        return view_func(request, *args, **kwargs)

    return wrapper


def department_required(department_code):
    """
    Example:

    @department_required("LABORATORY")
    def laboratory_dashboard(request):
        ...
    """

    def decorator(view_func):

        @wraps(view_func)
        @login_required
        def wrapper(request, *args, **kwargs):

            if not has_active_department(
                request.user,
                department_code,
            ):
                raise PermissionDenied(
                    "You are not authorized to access this department."
                )

            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator


def department_role_required(department_code, role):
    """
    Example:

    @department_role_required("PHARMACY", "PHARMACIST")
    def dispense_medicine(request):
        ...
    """

    def decorator(view_func):

        @wraps(view_func)
        @login_required
        def wrapper(request, *args, **kwargs):

            if not has_department_role(
                request.user,
                department_code,
                role,
            ):
                raise PermissionDenied(
                    "Your department role does not permit this action."
                )

            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator
