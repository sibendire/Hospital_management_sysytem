from django.contrib import admin

from .models import (
    IntegrationPartner,
    APIAccessLog,
)


@admin.register(IntegrationPartner)
class IntegrationPartnerAdmin(admin.ModelAdmin):

    list_display = (
        "name",
        "code",
        "organization_type",
        "is_active",
        "created_at",
    )

    list_filter = (
        "organization_type",
        "is_active",
    )

    search_fields = (
        "name",
        "code",
        "contact_email",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )


@admin.register(APIAccessLog)
class APIAccessLogAdmin(admin.ModelAdmin):

    list_display = (
        "created_at",
        "partner",
        "actor",
        "method",
        "path",
        "status_code",
        "remote_address",
    )

    list_filter = (
        "method",
        "status_code",
        "created_at",
    )

    search_fields = (
        "path",
        "partner__name",
        "actor__username",
        "request_id",
    )

    readonly_fields = (
        "request_id",
        "partner",
        "actor",
        "method",
        "path",
        "status_code",
        "remote_address",
        "duration_ms",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser