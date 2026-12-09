
from django.urls import path

from . import views


app_name = "wards"


urlpatterns = [
    # --------------------------------------------------------
    # WARD DASHBOARD
    # --------------------------------------------------------

    path(
        "",
        views.ward_dashboard,
        name="dashboard",
    ),

    # --------------------------------------------------------
    # ADMISSION REQUESTS
    # --------------------------------------------------------

    path(
        "requests/",
        views.admission_request_list,
        name="admission_request_list",
    ),

    path(
        "requests/new/",
        views.admission_request_create,
        name="admission_request_create",
    ),

    path(
        "requests/<int:pk>/",
        views.admission_request_detail,
        name="admission_request_detail",
    ),

    path(
        "requests/<int:pk>/review/",
        views.admission_request_review,
        name="admission_request_review",
    ),

    path(
        "requests/<int:pk>/allocate/",
        views.admission_request_allocate,
        name="admission_request_allocate",
    ),

    # --------------------------------------------------------
    # INPATIENT ADMISSIONS
    # --------------------------------------------------------

    path(
        "admissions/",
        views.admission_list,
        name="admission_list",
    ),

    path(
        "admissions/<int:pk>/",
        views.admission_detail,
        name="admission_detail",
    ),

    path(
        "admissions/<int:pk>/transfer/",
        views.admission_transfer,
        name="admission_transfer",
    ),

    path(
        "admissions/<int:pk>/discharge/",
        views.admission_discharge,
        name="admission_discharge",
    ),

    # --------------------------------------------------------
    # NURSING NOTES
    # --------------------------------------------------------

    path(
        "admissions/<int:admission_id>/nursing-notes/new/",
        views.nursing_note_create,
        name="nursing_note_create",
    ),

    # --------------------------------------------------------
    # PATIENT OBSERVATIONS
    # --------------------------------------------------------

    path(
        "admissions/<int:admission_id>/observations/new/",
        views.patient_observation_create,
        name="patient_observation_create",
    ),

    # --------------------------------------------------------
    # BED MANAGEMENT
    # --------------------------------------------------------

    path(
        "beds/",
        views.bed_list,
        name="bed_list",
    ),

    path(
        "management/<int:ward_id>/beds/new/",
        views.bed_register,
        name="bed_register",
    ),

    path(
        "beds/<int:pk>/edit/",
        views.bed_edit,
        name="bed_edit",
    ),
    # --------------------------------------------------------
    # WARD REGISTRATION AND MANAGEMENT
    # --------------------------------------------------------

    path(
        "management/",
        views.ward_list,
        name="ward_list",
    ),

    path(
        "management/new/",
        views.ward_create,
        name="ward_create",
    ),

    path(
        "management/<int:pk>/edit/",
        views.ward_edit,
        name="ward_edit",
    ),

]
