
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone



class Ward(models.Model):

    WARD_TYPES = [
        ("GENERAL", "General"),
        ("MEDICAL", "Medical"),
        ("SURGICAL", "Surgical"),
        ("MATERNITY", "Maternity"),
        ("PEDIATRIC", "Pediatric"),
        ("ICU", "ICU"),
        ("PRIVATE", "Private"),
    ]

    name = models.CharField(max_length=150)
    ward_type = models.CharField(
        max_length=30,
        choices=WARD_TYPES,
        default="GENERAL",
    )
    description = models.TextField(blank=True)
    location = models.CharField(max_length=150, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def total_beds(self):
        return self.beds.count()

    @property
    def occupied_beds(self):
        return self.beds.filter(status="OCCUPIED").count()

    @property
    def available_beds(self):
        return self.beds.filter(status="AVAILABLE").count()


class Bed(models.Model):

    STATUS_CHOICES = [
        ("AVAILABLE", "Available"),
        ("OCCUPIED", "Occupied"),
        ("MAINTENANCE", "Maintenance"),
    ]

    ward = models.ForeignKey(
        Ward,
        on_delete=models.CASCADE,
        related_name="beds",
    )
    bed_number = models.CharField(max_length=50)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="AVAILABLE",
    )
    bed_type = models.CharField(
        max_length=50,
        default="Standard",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["bed_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["ward", "bed_number"],
                name="unique_bed_per_ward",
            )
        ]

    def __str__(self):
        return f"{self.ward.name} - {self.bed_number}"


class AdmissionRequest(models.Model):
    """
    A doctor's request for inpatient admission.

    This is separate from Admission so patients can remain on
    the waiting list without occupying a bed.
    """

    STATUS_CHOICES = [
        ("REQUESTED", "Requested"),
        ("APPROVED", "Approved"),
        ("WAITING", "Waiting for Bed"),
        ("ALLOCATED", "Bed Allocated"),
        ("REJECTED", "Rejected"),
        ("CANCELLED", "Cancelled"),
    ]

    PRIORITY_CHOICES = [
        ("ROUTINE", "Routine"),
        ("URGENT", "Urgent"),
        ("EMERGENCY", "Emergency"),
    ]

    ADMISSION_TYPES = [
        ("GENERAL", "General"),
        ("MEDICAL", "Medical"),
        ("SURGICAL", "Surgical"),
        ("MATERNITY", "Maternity"),
        ("PEDIATRIC", "Pediatric"),
        ("ICU", "Intensive Care"),
        ("OTHER", "Other"),
    ]

    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.PROTECT,
        related_name="ward_admission_requests",
    )

    recommended_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ward_admission_recommendations",
    )

    requested_ward = models.ForeignKey(
        Ward,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="admission_requests",
    )

    admission_type = models.CharField(
        max_length=20,
        choices=ADMISSION_TYPES,
        default="GENERAL",
    )

    priority = models.CharField(
        max_length=20,
        choices=PRIORITY_CHOICES,
        default="ROUTINE",
    )

    diagnosis = models.TextField()
    clinical_reason = models.TextField()
    special_requirements = models.TextField(blank=True)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="REQUESTED",
        db_index=True,
    )

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_ward_admission_requests",
    )

    review_notes = models.TextField(blank=True)
    requested_at = models.DateTimeField(default=timezone.now)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-requested_at"]
        indexes = [
            models.Index(
                fields=["status", "priority", "requested_at"],
                name="ward_req_status_priority_idx",
            ),
            models.Index(
                fields=["patient", "status"],
                name="ward_req_patient_status_idx",
            ),
        ]

    def __str__(self):
        return (
            f"Admission request - {self.patient} "
            f"({self.get_status_display()})"
        )


class Admission(models.Model):

    STATUS_CHOICES = [
        ("ADMITTED", "Admitted"),
        ("DISCHARGED", "Discharged"),
        ("TRANSFERRED", "Transferred"),
    ]

    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.PROTECT,
        related_name="admissions",
    )

    ward = models.ForeignKey(
        Ward,
        on_delete=models.PROTECT,
        related_name="admissions",
    )

    bed = models.ForeignKey(
        Bed,
        on_delete=models.PROTECT,
        related_name="admissions",
    )

    admission_date = models.DateTimeField(auto_now_add=True)
    discharge_date = models.DateTimeField(null=True, blank=True)
    reason = models.TextField(blank=True)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="ADMITTED",
        db_index=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-admission_date"]
        indexes = [
            models.Index(
                fields=["patient", "status"],
                name="ward_adm_patient_status_idx",
            ),
            models.Index(
                fields=["ward", "status"],
                name="ward_adm_ward_status_idx",
            ),
        ]

    def __str__(self):
        return f"{self.patient} - {self.ward}"


class BedAllocation(models.Model):
    """
    Records every bed assignment during an admission.

    A released allocation remains in the database as history.
    """

    admission = models.ForeignKey(
        Admission,
        on_delete=models.PROTECT,
        related_name="bed_allocations",
    )

    ward = models.ForeignKey(
        Ward,
        on_delete=models.PROTECT,
        related_name="bed_allocations",
    )

    bed = models.ForeignKey(
        Bed,
        on_delete=models.PROTECT,
        related_name="allocations",
    )

    allocated_at = models.DateTimeField(default=timezone.now)
    released_at = models.DateTimeField(null=True, blank=True)

    allocation_reason = models.TextField(blank=True)
    release_reason = models.TextField(blank=True)

    is_active = models.BooleanField(default=True, db_index=True)

    allocated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ward_bed_allocations",
    )

    released_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="released_ward_bed_allocations",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-allocated_at"]
        indexes = [
            models.Index(
                fields=["bed", "is_active"],
                name="ward_alloc_bed_active_idx",
            ),
            models.Index(
                fields=["admission", "is_active"],
                name="ward_alloc_adm_active_idx",
            ),
        ]

    def __str__(self):
        return (
            f"{self.admission.patient} - "
            f"{self.ward.name} - {self.bed.bed_number}"
        )


class WardTransfer(models.Model):
    """
    Permanent record of a patient's movement between beds or wards.
    """

    admission = models.ForeignKey(
        Admission,
        on_delete=models.PROTECT,
        related_name="transfers",
    )

    from_ward = models.ForeignKey(
        Ward,
        on_delete=models.PROTECT,
        related_name="transfers_from",
    )

    from_bed = models.ForeignKey(
        Bed,
        on_delete=models.PROTECT,
        related_name="transfers_from",
    )

    to_ward = models.ForeignKey(
        Ward,
        on_delete=models.PROTECT,
        related_name="transfers_to",
    )

    to_bed = models.ForeignKey(
        Bed,
        on_delete=models.PROTECT,
        related_name="transfers_to",
    )

    transfer_reason = models.TextField()

    clinical_notes = models.TextField(blank=True)

    authorized_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="authorized_ward_transfers",
    )

    transferred_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_ward_transfers",
    )

    transferred_at = models.DateTimeField(default=timezone.now)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-transferred_at"]
        indexes = [
            models.Index(
                fields=["admission", "transferred_at"],
                name="ward_transfer_adm_date_idx",
            )
        ]

    def __str__(self):
        return (
            f"{self.admission.patient}: "
            f"{self.from_ward} to {self.to_ward}"
        )


class NursingNote(models.Model):

    NOTE_TYPES = [
        ("ASSESSMENT", "Nursing Assessment"),
        ("PROGRESS", "Progress Note"),
        ("CARE_PLAN", "Care Plan"),
        ("MEDICATION", "Medication Note"),
        ("HANDOVER", "Shift Handover"),
        ("OTHER", "Other"),
    ]

    admission = models.ForeignKey(
        Admission,
        on_delete=models.PROTECT,
        related_name="nursing_notes",
    )

    note_type = models.CharField(
        max_length=20,
        choices=NOTE_TYPES,
        default="PROGRESS",
    )

    title = models.CharField(max_length=200, blank=True)
    content = models.TextField()

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ward_nursing_notes",
    )

    recorded_at = models.DateTimeField(default=timezone.now)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-recorded_at"]
        indexes = [
            models.Index(
                fields=["admission", "recorded_at"],
                name="ward_nursing_adm_date_idx",
            )
        ]

    def __str__(self):
        return f"{self.get_note_type_display()} - {self.admission.patient}"


class PatientObservation(models.Model):
    """
    Time-stamped inpatient observations.

    Blood pressure is stored as text to support entries such as
    120/80 mmHg without losing the original clinical notation.
    """

    admission = models.ForeignKey(
        Admission,
        on_delete=models.PROTECT,
        related_name="observations",
    )

    temperature = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(0),
        ],
    )

    blood_pressure = models.CharField(max_length=30, blank=True)

    pulse_rate = models.PositiveSmallIntegerField(null=True, blank=True)
    respiratory_rate = models.PositiveSmallIntegerField(null=True, blank=True)

    oxygen_saturation = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )

    weight = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
    )

    height = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
    )

    blood_glucose = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
    )

    pain_score = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
    )

    consciousness_level = models.CharField(
        max_length=100,
        blank=True,
    )

    additional_notes = models.TextField(blank=True)

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ward_patient_observations",
    )

    recorded_at = models.DateTimeField(default=timezone.now)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-recorded_at"]
        indexes = [
            models.Index(
                fields=["admission", "recorded_at"],
                name="ward_obs_adm_date_idx",
            )
        ]

    def __str__(self):
        return f"Observation - {self.admission.patient} - {self.recorded_at}"


class Discharge(models.Model):
    """
    Clinical discharge documentation.

    Financial clearance is deliberately not treated as clinical
    discharge authorization.
    """

    DISCHARGE_TYPES = [
        ("NORMAL", "Normal Discharge"),
        ("REFERRED", "Referred"),
        ("TRANSFERRED", "Transferred to Another Facility"),
        ("DAMA", "Discharged Against Medical Advice"),
        ("DECEASED", "Deceased"),
    ]

    admission = models.OneToOneField(
        Admission,
        on_delete=models.PROTECT,
        related_name="discharge_record",
    )

    discharge_type = models.CharField(
        max_length=20,
        choices=DISCHARGE_TYPES,
        default="NORMAL",
    )

    clinical_summary = models.TextField()
    treatment_given = models.TextField(blank=True)
    discharge_condition = models.TextField(blank=True)
    medication_instructions = models.TextField(blank=True)
    follow_up_instructions = models.TextField(blank=True)

    discharged_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_patient_discharges",
    )

    authorized_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="authorized_patient_discharges",
    )

    discharged_at = models.DateTimeField(default=timezone.now)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-discharged_at"]

    def __str__(self):
        return f"Discharge - {self.admission.patient}"
