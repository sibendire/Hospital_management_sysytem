from django.urls import path

from .views import (
    APIHealthView,
    FHIRMetadataView,
)


app_name = "api"


urlpatterns = [

    path(
        "health/",
        APIHealthView.as_view(),
        name="health",
    ),

    path(
        "fhir/metadata",
        FHIRMetadataView.as_view(),
        name="fhir-metadata",
    ),

]