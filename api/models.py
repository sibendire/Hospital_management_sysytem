import uuid

from django.conf import settings
from django.db import models


class IntegrationPartner(models.Model):

    class OrganizationType(models.TextChoices):
        HOSPITAL = "HOSPITAL", "Hospital"
        LABORATORY = "LABORATORY", "Laboratory"
        PHARMACY = "PHARMACY", "Pharmacy"
        INSURANCE = "INSURANCE", "Insurance Provider"
        PAYMENT = "PAYMENT", "Payment Provider"
        GOVERNMENT = "GOVERNMENT", "Government Health Agency"
        OTHER = "OTHER", "Other"

    name = models.CharField(max_length=200)

    code = models.SlugField(
        max_length=60,
        unique=True,
    )

    organization_type = models.CharField(
        max_length=20,
        choices=OrganizationType.choices,
        default=OrganizationType.OTHER,
    )

    oauth_application = models.OneToOneField(
        "oauth2_provider.Application",
        on_delete=models.PROTECT,
        related_name="medicare_integration_partner",
    )

    contact_email = models.EmailField(blank=True)

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

        verbose_name = "Integration Partner"

        verbose_name_plural = "Integration Partners"

    def __str__(self):
        return self.name


class APIAccessLog(models.Model):

    request_id = models.UUIDField(
        default=uuid.uuid4,
        editable=False,
        db_index=True,
    )

    partner = models.ForeignKey(
        IntegrationPartner,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="api_access_logs",
    )

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="api_access_logs",
    )

    method = models.CharField(max_length=10)

    path = models.CharField(max_length=500)

    status_code = models.PositiveSmallIntegerField()

    remote_address = models.GenericIPAddressField(
        null=True,
        blank=True,
    )

    duration_ms = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

        indexes = [
            models.Index(
                fields=["-created_at"],
                name="api_access_created_idx",
            ),
            models.Index(
                fields=["partner", "-created_at"],
                name="api_partner_created_idx",
            ),
        ]

    def __str__(self):
        return f"{self.method} {self.path} ({self.status_code})"