from django.urls import path
from . import views

app_name = "accounts"

urlpatterns = [
    path("", views.home, name="home"),

    path("signup/", views.signup_view, name="signup"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("dashboard/", views.dashboard, name="dashboard"),

    # =====================================================
    # DEPARTMENT MANAGEMENT
    # =====================================================

    path(
        "departments/",
        views.department_list,
        name="department_list",
    ),

    path(
        "departments/create/",
        views.department_create,
        name="department_create",
    ),

    path(
        "departments/<int:department_id>/",
        views.department_detail,
        name="department_detail",
    ),

    path(
        "departments/<int:department_id>/edit/",
        views.department_update,
        name="department_update",
    ),

    path(
        "departments/<int:department_id>/toggle-status/",
        views.toggle_department_status,
        name="toggle_department_status",
    ),

    # =====================================================
    # STAFF MANAGEMENT
    # =====================================================

    path(
        "staff/",
        views.staff_list,
        name="staff_list",
    ),

    path(
        "staff/create/",
        views.staff_create,
        name="staff_create",
    ),

    path(
        "staff/<int:staff_id>/edit/",
        views.staff_update,
        name="staff_update",
    ),

    path(
        "staff/<int:staff_id>/assign/",
        views.assign_staff_department,
        name="assign_staff_department",
    ),

    path(
        "staff/<int:staff_id>/assignment/<int:assignment_id>/deactivate/",
        views.deactivate_staff_assignment,
        name="deactivate_staff_assignment",
    ),

    path(
        "staff/<int:staff_id>/toggle-status/",
        views.toggle_staff_status,
        name="toggle_staff_status",
    ),
]