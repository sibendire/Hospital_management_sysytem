from django.utils import timezone

from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class APIHealthView(APIView):

    permission_classes = [AllowAny]

    authentication_classes = []

    def get(self, request):

        return Response({
            "application": "MediCare HMS",
            "status": "operational",
            "api_version": "v1",
        })


class FHIRMetadataView(APIView):
    """
    Initial FHIR R4 CapabilityStatement.

    Resource operations will be added as their
    corresponding FHIR adapters are implemented.
    """

    permission_classes = [AllowAny]

    authentication_classes = []

    def get(self, request):

        capability_statement = {
            "resourceType": "CapabilityStatement",
            "id": "medicare-hms",
            "status": "active",
            "date": timezone.now().isoformat(),
            "kind": "instance",
            "software": {
                "name": "MediCare HMS",
            },
            "implementation": {
                "description": (
                    "MediCare HMS Healthcare Interoperability API"
                ),
                "url": request.build_absolute_uri("/"),
            },
            "fhirVersion": "4.0.1",
            "format": [
                "application/fhir+json",
                "application/json",
            ],
            "rest": [
                {
                    "mode": "server",
                }
            ],
        }

        return Response(
            capability_statement,
            content_type="application/fhir+json",
        )