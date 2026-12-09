from django.contrib import messages
from django.contrib.auth import (
    authenticate,
    login,
    logout,
    get_user_model,
)
from django.contrib.auth.decorators import login_required
from django.core.exceptions import (
    PermissionDenied,
    ValidationError,
)
from django.db import transaction
from django.db.models import Q, Count
from django.shortcuts import (
    get_object_or_404,
    redirect,
    render,
)
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from patients.models import Patient

from .forms import (
    StaffRegistrationForm,
    StaffUserUpdateForm,
    StaffProfileUpdateForm,
    DepartmentAssignmentForm,
    DepartmentForm,
)

from .models import (
    Department,
    StaffProfile,
    DepartmentAssignment,
)

from .permissions import (
    can_access_hms,
    can_manage_staff,
    has_django_permission,
    staff_manager_required,
    require_hms_access,
)

from .services import (
    create_staff_account,
    create_or_update_assignment,
    deactivate_assignment as deactivate_assignment_service,
    set_staff_status,
    create_department,
    update_department,
    set_department_status,
)

User = get_user_model()

User = get_user_model()


# =========================================================
# HOME
# =========================================================

def home(request):
    if request.user.is_authenticated and can_access_hms(request.user):
        return redirect("accounts:dashboard")

    return render(request, "home.html")


# =========================================================
# PUBLIC SIGNUP DISABLED
# =========================================================

def signup_view(request):
    """
    Hospital accounts must be created by authorized
    administrators or staff managers.

    Keep this view temporarily so old signup links do not
    produce a 404 response.
    """

    messages.info(
        request,
        "Hospital accounts are created by authorized administrators. "
        "Please contact the hospital administrator."
    )

    return redirect("login")


# =========================================================
# LOGIN
# =========================================================

def login_view(request):

    if request.user.is_authenticated and can_access_hms(request.user):
        return redirect("accounts:dashboard")

    if request.method == "POST":

        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        if not username or not password:
            messages.error(
                request,
                "Enter both your username and password.",
            )

            return render(
                request,
                "accounts/login.html",
            )

        user = authenticate(
            request,
            username=username,
            password=password,
        )

        if user is None:
            messages.error(
                request,
                "Invalid username or password.",
            )

            return render(
                request,
                "accounts/login.html",
            )

        if not user.is_active:
            messages.error(
                request,
                "Your account is inactive. Contact the administrator.",
            )

            return render(
                request,
                "accounts/login.html",
            )

        if not can_access_hms(user):
            messages.error(
                request,
                (
                    "Your account does not currently have "
                    "an active hospital staff assignment. "
                    "Contact the administrator."
                ),
            )

            return render(
                request,
                "accounts/login.html",
            )

        login(request, user)

        messages.success(
            request,
            "Welcome to MediCare HMS.",
        )

        next_url = request.POST.get("next") or request.GET.get("next")

        if next_url and url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(next_url)

        return redirect("accounts:dashboard")

    return render(
        request,
        "accounts/login.html",
    )


# =========================================================
# LOGOUT
# =========================================================

@login_required
@require_POST
def logout_view(request):

    logout(request)

    messages.success(
        request,
        "You have logged out successfully.",
    )

    return redirect("accounts:home")


# =========================================================
# DASHBOARD
# =========================================================

@login_required
@require_hms_access
def dashboard(request):

    # Do not expose patient records to every logged-in employee.
    # The patient list is shown only when the user has the
    # corresponding Django permission.

    if has_django_permission(
        request.user,
        "patients.view_patient",
    ):
        patients = Patient.objects.order_by("-created_at")

        patients_count = patients.count()
        recent_patients = patients[:5]

    else:
        patients_count = 0
        recent_patients = Patient.objects.none()

    context = {
        "patients_count": patients_count,
        "patients": recent_patients,
    }

    return render(
        request,
        "accounts/dashboard.html",
        context,
    )


# =========================================================
# STAFF LIST
# =========================================================

@staff_manager_required
def staff_list(request):

    staff_members = (
        StaffProfile.objects
        .select_related("user")
        .prefetch_related(
            "department_assignments__department"
        )
        .order_by("user__username")
    )

    return render(
        request,
        "accounts/staff_list.html",
        {
            "staff_members": staff_members,
        },
    )


# =========================================================
# CREATE STAFF ACCOUNT
# =========================================================

@staff_manager_required
@transaction.atomic
def staff_create(request):

    if request.method == "POST":

        form = StaffRegistrationForm(request.POST)

        if form.is_valid():

            try:
                staff_profile = create_staff_account(
                    form=form,
                    assigned_by=request.user,
                )

            except ValidationError as exc:
                form.add_error(None, exc)

            else:
                messages.success(
                    request,
                    (
                        f"Staff account for "
                        f"{staff_profile.full_name} was created "
                        "and assigned successfully."
                    ),
                )

                return redirect("accounts:staff_list")

    else:
        form = StaffRegistrationForm()

    return render(
        request,
        "accounts/staff_form.html",
        {
            "form": form,
            "page_title": "Register Staff Member",
            "is_create": True,
        },
    )


# =========================================================
# UPDATE STAFF DETAILS
# =========================================================

@staff_manager_required
@transaction.atomic
def staff_update(request, staff_id):

    staff_profile = get_object_or_404(
        StaffProfile.objects.select_related("user"),
        pk=staff_id,
    )

    user = staff_profile.user

    if request.method == "POST":

        user_form = StaffUserUpdateForm(
            request.POST,
            instance=user,
        )

        profile_form = StaffProfileUpdateForm(
            request.POST,
            instance=staff_profile,
        )

        if user_form.is_valid() and profile_form.is_valid():

            user_form.save()
            profile_form.save()

            messages.success(
                request,
                "Staff information updated successfully.",
            )

            return redirect("staff_list")

    else:

        user_form = StaffUserUpdateForm(
            instance=user,
        )

        profile_form = StaffProfileUpdateForm(
            instance=staff_profile,
        )

    return render(
        request,
        "accounts/staff_form.html",
        {
            "user_form": user_form,
            "profile_form": profile_form,
            "staff_profile": staff_profile,
            "page_title": "Update Staff Information",
            "is_create": False,
        },
    )


# =========================================================
# ASSIGN STAFF TO A DEPARTMENT
# =========================================================

@staff_manager_required
@transaction.atomic
def assign_staff_department(request, staff_id):

    staff_profile = get_object_or_404(
        StaffProfile.objects.select_related("user"),
        pk=staff_id,
    )

    if request.method == "POST":

        form = DepartmentAssignmentForm(request.POST)

        if form.is_valid():

            try:
                create_or_update_assignment(
                    staff_profile=staff_profile,
                    department=form.cleaned_data["department"],
                    role=form.cleaned_data["role"],
                    assigned_by=request.user,
                )

            except ValidationError as exc:
                form.add_error(None, exc)

            else:
                messages.success(
                    request,
                    (
                        f"{staff_profile.full_name} has been "
                        "assigned successfully."
                    ),
                )

                return redirect("staff_list")

    else:
        form = DepartmentAssignmentForm()

    return render(
        request,
        "accounts/assignment_form.html",
        {
            "form": form,
            "staff_profile": staff_profile,
        },
    )


# =========================================================
# DEACTIVATE DEPARTMENT ASSIGNMENT
# =========================================================

@staff_manager_required
@require_POST
def deactivate_staff_assignment(
    request,
    staff_id,
    assignment_id,
):

    assignment = get_object_or_404(
        DepartmentAssignment.objects.select_related(
            "staff",
            "staff__user",
            "department",
        ),
        pk=assignment_id,
        staff_id=staff_id,
    )

    deactivate_assignment_service(
        assignment=assignment,
        changed_by=request.user,
    )

    messages.success(
        request,
        (
            f"{assignment.staff.full_name}'s assignment to "
            f"{assignment.department.name} has been deactivated."
        ),
    )

    return redirect("staff_list")


# =========================================================
# ACTIVATE / DEACTIVATE STAFF ACCOUNT
# =========================================================

@staff_manager_required
@require_POST
def toggle_staff_status(request, staff_id):

    staff_profile = get_object_or_404(
        StaffProfile.objects.select_related("user"),
        pk=staff_id,
    )

    user = staff_profile.user

    # Prevent accidental deactivation of the current manager.
    if user.pk == request.user.pk:
        messages.error(
            request,
            "You cannot deactivate your own account here.",
        )

        return redirect("staff_list")

    # Never deactivate a system superuser through this view.
    if user.is_superuser:
        raise PermissionDenied(
            "A superuser account cannot be managed through this action."
        )

    new_status = not user.is_active

    try:
        set_staff_status(
            staff_profile=staff_profile,
            is_active=new_status,
        )

    except ValidationError as exc:
        messages.error(request, str(exc))

        return redirect("staff_list")

    messages.success(
        request,
        (
            f"{user.get_username()}'s account has been "
            f"{'activated' if new_status else 'deactivated'}."
        ),
    )

    return redirect("staff_list")


    # =========================================================
# DEPARTMENT MANAGEMENT
# =========================================================

@staff_manager_required
def department_list(request):
    """
    Display registered hospital departments.

    Supports searching by department name/code and
    filtering by active status.
    """

    departments = Department.objects.annotate(
        active_staff_count=Count(
            "staff_assignments",
            filter=Q(
                staff_assignments__is_active=True,
                staff_assignments__staff__is_active=True,
                staff_assignments__staff__user__is_active=True,
            ),
            distinct=True,
        )
    )

    search_query = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "all")

    if search_query:
        departments = departments.filter(
            Q(name__icontains=search_query)
            | Q(code__icontains=search_query)
            | Q(description__icontains=search_query)
        )

    if status_filter == "active":
        departments = departments.filter(is_active=True)

    elif status_filter == "inactive":
        departments = departments.filter(is_active=False)

    departments = departments.order_by("name")

    context = {
        "departments": departments,
        "search_query": search_query,
        "status_filter": status_filter,
        "total_departments": Department.objects.count(),
        "active_departments": Department.objects.filter(
            is_active=True
        ).count(),
        "inactive_departments": Department.objects.filter(
            is_active=False
        ).count(),
    }

    return render(
        request,
        "accounts/department_list.html",
        context,
    )


@staff_manager_required
def department_create(request):
    """
    Register a new hospital department.
    """

    if request.method == "POST":
        form = DepartmentForm(request.POST)

        if form.is_valid():
            try:
                department = create_department(form)

            except ValidationError as exc:
                form.add_error(None, exc)

            else:
                messages.success(
                    request,
                    f"{department.name} department was registered successfully.",
                )

                return redirect("accounts:department_list")

    else:
        form = DepartmentForm()

    return render(
        request,
        "accounts/department_form.html",
        {
            "form": form,
            "page_title": "Register Department",
            "is_create": True,
        },
    )


@staff_manager_required
def department_detail(request, department_id):
    """
    Display department information and its staff assignments.
    """

    department = get_object_or_404(
        Department,
        pk=department_id,
    )

    assignments = (
        DepartmentAssignment.objects
        .filter(department=department)
        .select_related(
            "staff",
            "staff__user",
            "assigned_by",
        )
        .order_by(
            "-is_active",
            "staff__user__username",
        )
    )

    return render(
        request,
        "accounts/department_detail.html",
        {
            "department": department,
            "assignments": assignments,
            "active_assignments": assignments.filter(
                is_active=True
            ),
            "inactive_assignments": assignments.filter(
                is_active=False
            ),
        },
    )


@staff_manager_required
def department_update(request, department_id):
    """
    Update department name and description.

    The department code is locked after creation.
    """

    department = get_object_or_404(
        Department,
        pk=department_id,
    )

    if request.method == "POST":
        form = DepartmentForm(
            request.POST,
            instance=department,
        )

        if form.is_valid():
            try:
                update_department(
                    department=department,
                    form=form,
                )

            except ValidationError as exc:
                form.add_error(None, exc)

            else:
                messages.success(
                    request,
                    f"{department.name} department was updated successfully.",
                )

                return redirect(
                    "accounts:department_detail",
                    department_id=department.pk,
                )

    else:
        form = DepartmentForm(instance=department)

    return render(
        request,
        "accounts/department_form.html",
        {
            "form": form,
            "department": department,
            "page_title": "Update Department",
            "is_create": False,
        },
    )


@staff_manager_required
@require_POST
def toggle_department_status(request, department_id):
    """
    Activate or deactivate a department.

    This action must use POST, not GET.
    """

    department = get_object_or_404(
        Department,
        pk=department_id,
    )

    new_status = not department.is_active

    try:
        set_department_status(
            department=department,
            is_active=new_status,
        )

    except ValidationError as exc:
        messages.error(request, str(exc))

        return redirect(
            "accounts:department_detail",
            department_id=department.pk,
        )

    if new_status:
        messages.success(
            request,
            f"{department.name} department has been activated. "
            "Previous staff assignments remain inactive.",
        )
    else:
        messages.success(
            request,
            f"{department.name} department has been deactivated. "
            "Its active staff assignments have also been deactivated.",
        )

    return redirect(
        "accounts:department_detail",
        department_id=department.pk,
    )
