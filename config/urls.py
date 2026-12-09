
from django.contrib import admin
from django.urls import path, include

from django.conf import settings
from django.conf.urls.static import static


urlpatterns = [

    # ADMIN
    path("admin/", admin.site.urls),

    # ACCOUNTS
    path("", include("accounts.urls", namespace="accounts")),

    # PATIENTS
    path("", include("patients.urls", namespace="patients")),

    # LABORATORY
    path(
        "laboratory/",
        include("laboratory.urls", namespace="laboratory")
    ),

    # PHARMACY
    path(
        "pharmacy/",
        include("pharmacy.urls", namespace="pharmacy")
    ),

    # BILLING
    path(
        "billing/",
        include("billing.urls", namespace="billing")
    ),

    # WARDS
    path(
        "wards/",
        include("wards.urls", namespace="wards")
    ),

    # CONSULTATIONS
    path(
        "consultations/",
        include("consultations.urls", namespace="consultations")
    ),

    # NOTIFICATIONS
    path("notifications/", include("notifications.urls")),
]


# DEVELOPMENT STATIC AND MEDIA FILES
if settings.DEBUG:

    urlpatterns += static(
        settings.STATIC_URL,
        document_root=settings.STATIC_ROOT
    )

    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
