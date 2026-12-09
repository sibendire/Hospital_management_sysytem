from rest_framework.permissions import BasePermission

from .models import IntegrationPartner


class HasFHIRScope(BasePermission):
    """
    Allows either:
    - An active OAuth integration partner with the required scopes.
    - An authenticated internal user with the required Django permissions.

    Subclasses should define required_scopes and
    required_permissions.
    """

    required_scopes = ()

    required_permissions = ()

    def has_permission(self, request, view):

        token = request.auth

        # External OAuth 2.0 integration.
        if token is not None:

            application = getattr(
                token,
                "application",
                None,
            )

            if application is None:
                return False

            partner = IntegrationPartner.objects.filter(
                oauth_application=application,
                is_active=True,
            ).first()

            if partner is None:
                return False

            granted_scopes = set(
                (getattr(token, "scope", "") or "").split()
            )

            if not set(self.required_scopes).issubset(
                granted_scopes
            ):
                return False

            request._request.api_partner = partner

            return True

        # Internal MediCare HMS user.
        user = request.user

        if not user or not user.is_authenticated:
            return False

        if not user.is_active:
            return False

        if user.is_superuser:
            return True

        if not self.required_permissions:
            return False

        return user.has_perms(
            self.required_permissions
        )


class PatientReadAccess(HasFHIRScope):

    required_scopes = ("patient.read",)

    required_permissions = ("patients.view_patient",)


class PatientWriteAccess(HasFHIRScope):

    required_scopes = ("patient.write",)

    required_permissions = ("patients.add_patient",)