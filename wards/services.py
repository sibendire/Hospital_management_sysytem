
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from patients.models import Patient

from .models import (
    Admission,
    AdmissionRequest,
    Bed,
    BedAllocation,
    Discharge,
    NursingNote,
    PatientObservation,
    Ward,
    WardTransfer,
)


# ============================================================
# COMMON VALIDATION
# ============================================================

def _validate_actor(actor):
    """
    Ensure that an operation is performed by an authenticated,
    active user.

    Role-based authorization should also be enforced by the
    relevant views and permission decorators.
    """
    if (
        actor is None
        or not getattr(actor, "is_authenticated", False)
        or not getattr(actor, "is_active", False)
    ):
        raise ValidationError(
            "An authenticated and active staff account is required."
        )


def _get_active_admission(admission_id):
    """
    Retrieve and lock an admission that is still active.
    """
    try:
        admission = (
            Admission.objects
            .select_for_update()
            .select_related("patient", "ward", "bed")
            .get(pk=admission_id)
        )
    except Admission.DoesNotExist:
        raise ValidationError("The requested admission does not exist.")

    if admission.status != "ADMITTED":
        raise ValidationError(
            "This operation is only permitted for an active admission."
        )

    if hasattr(admission, "discharge_record"):
        raise ValidationError(
            "This patient already has a discharge record."
        )

    return admission


def _get_active_allocation(admission):
    """
    Return the single active allocation for an admission.

    An admission must never be transferred or discharged if its
    current bed allocation is ambiguous or missing.
    """
    allocations = list(
        BedAllocation.objects
        .select_for_update()
        .filter(
            admission=admission,
            is_active=True,
        )
        .order_by("pk")
    )

    if len(allocations) != 1:
        raise ValidationError(
            "The admission must have exactly one active bed allocation. "
            "Please investigate its allocation history before proceeding."
        )

    return allocations[0]


def _lock_beds(*bed_ids):
    """
    Lock bed records in a consistent primary-key order.

    This reduces the possibility of deadlocks when two users
    attempt to allocate or transfer patients simultaneously.
    """
    unique_ids = sorted(set(bed_ids))

    beds = list(
        Bed.objects
        .select_for_update()
        .filter(pk__in=unique_ids)
        .order_by("pk")
    )

    if len(beds) != len(unique_ids):
        raise ValidationError("One or more selected beds do not exist.")

    return {bed.pk: bed for bed in beds}


def _ensure_bed_is_available(bed):
    """
    Validate both the stored bed status and allocation history.

    The Bed.status field and active BedAllocation records must
    agree before a new allocation is created.
    """
    if bed.status != "AVAILABLE":
        raise ValidationError(
            f"Bed {bed.bed_number} is not available."
        )

    if BedAllocation.objects.filter(
        bed=bed,
        is_active=True,
    ).exists():
        raise ValidationError(
            f"Bed {bed.bed_number} already has an active allocation."
        )


# ============================================================
# ADMISSION REQUESTS
# ============================================================

@transaction.atomic
def create_admission_request(
    *,
    patient_id,
    recommended_by,
    diagnosis,
    clinical_reason,
    admission_type="GENERAL",
    priority="ROUTINE",
    requested_ward_id=None,
    special_requirements="",
):
    """
    Create an inpatient admission request for an existing patient.

    No bed is occupied and no formal Admission is created here.
    """
    _validate_actor(recommended_by)

    if not diagnosis or not diagnosis.strip():
        raise ValidationError("An admission diagnosis is required.")

    if not clinical_reason or not clinical_reason.strip():
        raise ValidationError(
            "The clinical reason for admission is required."
        )

    try:
        patient = (
            Patient.objects
            .select_for_update()
            .get(pk=patient_id)
        )
    except Patient.DoesNotExist:
        raise ValidationError("The selected patient does not exist.")

    if Admission.objects.filter(
        patient=patient,
        status="ADMITTED",
    ).exists():
        raise ValidationError(
            "This patient already has an active inpatient admission."
        )

    active_request_exists = AdmissionRequest.objects.filter(
        patient=patient,
        status__in=[
            "REQUESTED",
            "APPROVED",
            "WAITING",
        ],
    ).exists()

    if active_request_exists:
        raise ValidationError(
            "This patient already has an unresolved admission request."
        )

    requested_ward = None

    if requested_ward_id is not None:
        try:
            requested_ward = Ward.objects.get(
                pk=requested_ward_id,
                active=True,
            )
        except Ward.DoesNotExist:
            raise ValidationError(
                "The selected ward does not exist or is inactive."
            )

    admission_request = AdmissionRequest(
        patient=patient,
        recommended_by=recommended_by,
        requested_ward=requested_ward,
        admission_type=admission_type,
        priority=priority,
        diagnosis=diagnosis.strip(),
        clinical_reason=clinical_reason.strip(),
        special_requirements=special_requirements.strip(),
        status="REQUESTED",
    )

    admission_request.full_clean()
    admission_request.save()

    return admission_request


@transaction.atomic
def review_admission_request(
    *,
    request_id,
    reviewed_by,
    decision,
    review_notes="",
):
    """
    Review an admission request.

    Supported decisions:
        APPROVED
        WAITING
        REJECTED
    """
    _validate_actor(reviewed_by)

    allowed_decisions = {
        "APPROVED",
        "WAITING",
        "REJECTED",
    }

    if decision not in allowed_decisions:
        raise ValidationError("Invalid admission request decision.")

    try:
        admission_request = (
            AdmissionRequest.objects
            .select_for_update()
            .select_related("patient", "requested_ward")
            .get(pk=request_id)
        )
    except AdmissionRequest.DoesNotExist:
        raise ValidationError("Admission request not found.")

    if admission_request.status not in {
        "REQUESTED",
        "WAITING",
    }:
        raise ValidationError(
            "This admission request can no longer be reviewed."
        )

    if decision == "APPROVED":
        if admission_request.requested_ward_id:
            if not admission_request.requested_ward.active:
                raise ValidationError(
                    "The requested ward is inactive. "
                    "Update the requested ward before approval."
                )

    admission_request.status = decision
    admission_request.reviewed_by = reviewed_by
    admission_request.review_notes = review_notes.strip()
    admission_request.reviewed_at = timezone.now()

    admission_request.full_clean()
    admission_request.save(
        update_fields=[
            "status",
            "reviewed_by",
            "review_notes",
            "reviewed_at",
            "updated_at",
        ]
    )

    return admission_request


# ============================================================
# FORMAL INPATIENT ADMISSION AND BED ALLOCATION
# ============================================================

@transaction.atomic
def admit_patient(
    *,
    admission_request_id,
    bed_id,
    admitted_by,
    allocation_reason="",
):
    """
    Formally admit a patient and allocate a bed.

    This operation:
      1. Locks the patient.
      2. Locks the admission request.
      3. Locks the selected bed.
      4. Checks for an existing active admission.
      5. Checks bed availability and allocation history.
      6. Creates Admission and BedAllocation records.
      7. Updates the bed and admission request statuses.

    All database changes are committed together.
    """
    _validate_actor(admitted_by)

    try:
        request_reference = (
            AdmissionRequest.objects
            .only("pk", "patient_id")
            .get(pk=admission_request_id)
        )
    except AdmissionRequest.DoesNotExist:
        raise ValidationError("Admission request not found.")

    # Lock the patient first. This serializes admission operations
    # for the same patient.
    try:
        patient = (
            Patient.objects
            .select_for_update()
            .get(pk=request_reference.patient_id)
        )
    except Patient.DoesNotExist:
        raise ValidationError("The patient no longer exists.")

    admission_request = (
        AdmissionRequest.objects
        .select_for_update()
        .select_related("requested_ward")
        .get(pk=admission_request_id)
    )

    if admission_request.status not in {
        "APPROVED",
        "WAITING",
    }:
        raise ValidationError(
            "Only approved or waiting admission requests can be allocated."
        )

    if Admission.objects.filter(
        patient=patient,
        status="ADMITTED",
    ).exists():
        raise ValidationError(
            "The patient already has an active admission."
        )

    try:
        bed = (
            Bed.objects
            .select_for_update()
            .select_related("ward")
            .get(pk=bed_id)
        )
    except Bed.DoesNotExist:
        raise ValidationError("The selected bed does not exist.")

    if not bed.ward.active:
        raise ValidationError("The selected ward is inactive.")

    if (
        admission_request.requested_ward_id
        and admission_request.requested_ward_id != bed.ward_id
    ):
        raise ValidationError(
            "The selected bed does not belong to the requested ward."
        )

    _ensure_bed_is_available(bed)

    admission = Admission(
        patient=patient,
        ward=bed.ward,
        bed=bed,
        reason=admission_request.clinical_reason,
        status="ADMITTED",
    )
    admission.save()

    allocation = BedAllocation(
        admission=admission,
        ward=bed.ward,
        bed=bed,
        allocation_reason=(
            allocation_reason.strip()
            or admission_request.clinical_reason
        ),
        allocated_by=admitted_by,
        is_active=True,
    )
    allocation.save()

    bed.status = "OCCUPIED"
    bed.save(update_fields=["status"])

    admission_request.status = "ALLOCATED"
    admission_request.save(
        update_fields=["status", "updated_at"]
    )

    return admission


# ============================================================
# PATIENT TRANSFERS
# ============================================================

@transaction.atomic
def transfer_patient(
    *,
    admission_id,
    destination_bed_id,
    transfer_reason,
    authorized_by,
    transferred_by,
    clinical_notes="",
):
    """
    Transfer an admitted patient to another bed or ward.

    The previous allocation is released, but never deleted.
    A new allocation is created and a WardTransfer history
    record captures the movement.
    """
    _validate_actor(authorized_by)
    _validate_actor(transferred_by)

    if not transfer_reason or not transfer_reason.strip():
        raise ValidationError("A transfer reason is required.")

    admission = _get_active_admission(admission_id)

    current_allocation = _get_active_allocation(admission)

    if current_allocation.bed_id == destination_bed_id:
        raise ValidationError(
            "The patient is already allocated to this bed."
        )

    locked_beds = _lock_beds(
        current_allocation.bed_id,
        destination_bed_id,
    )

    source_bed = locked_beds[current_allocation.bed_id]
    destination_bed = locked_beds[destination_bed_id]

    if source_bed.ward_id != current_allocation.ward_id:
        raise ValidationError(
            "The current allocation has inconsistent ward information."
        )

    if (
        admission.bed_id != source_bed.pk
        or admission.ward_id != source_bed.ward_id
    ):
        raise ValidationError(
            "The admission's current bed does not match its active "
            "allocation. Resolve this inconsistency before transferring."
        )

    if not destination_bed.ward.active:
        raise ValidationError(
            "The destination ward is inactive."
        )

    _ensure_bed_is_available(destination_bed)

    transfer_time = timezone.now()

    transfer = WardTransfer(
        admission=admission,
        from_ward=source_bed.ward,
        from_bed=source_bed,
        to_ward=destination_bed.ward,
        to_bed=destination_bed,
        transfer_reason=transfer_reason.strip(),
        clinical_notes=clinical_notes.strip(),
        authorized_by=authorized_by,
        transferred_by=transferred_by,
        transferred_at=transfer_time,
    )
    transfer.save()

    current_allocation.is_active = False
    current_allocation.released_at = transfer_time
    current_allocation.release_reason = (
        f"Transferred to {destination_bed.ward.name}, "
        f"bed {destination_bed.bed_number}."
    )
    current_allocation.released_by = transferred_by
    current_allocation.save(
        update_fields=[
            "is_active",
            "released_at",
            "release_reason",
            "released_by",
        ]
    )

    new_allocation = BedAllocation(
        admission=admission,
        ward=destination_bed.ward,
        bed=destination_bed,
        allocation_reason=transfer_reason.strip(),
        allocated_by=transferred_by,
        allocated_at=transfer_time,
        is_active=True,
    )
    new_allocation.save()

    source_bed.status = "AVAILABLE"
    source_bed.save(update_fields=["status"])

    destination_bed.status = "OCCUPIED"
    destination_bed.save(update_fields=["status"])

    admission.ward = destination_bed.ward
    admission.bed = destination_bed
    admission.save(update_fields=["ward", "bed"])

    return transfer


# ============================================================
# CLINICAL DISCHARGE
# ============================================================

@transaction.atomic
def discharge_patient(
    *,
    admission_id,
    discharge_type,
    clinical_summary,
    discharged_by,
    authorized_by,
    treatment_given="",
    discharge_condition="",
    medication_instructions="",
    follow_up_instructions="",
):
    """
    Clinically discharge a patient and release the allocated bed.

    Financial clearance is deliberately not checked here.
    Any outstanding invoice remains available to the billing team.
    """
    _validate_actor(discharged_by)
    _validate_actor(authorized_by)

    if not clinical_summary or not clinical_summary.strip():
        raise ValidationError(
            "A clinical discharge summary is required."
        )

    valid_discharge_types = {
        choice[0]
        for choice in Discharge.DISCHARGE_TYPES
    }

    if discharge_type not in valid_discharge_types:
        raise ValidationError("Invalid discharge type.")

    admission = _get_active_admission(admission_id)

    active_allocation = _get_active_allocation(admission)

    locked_beds = _lock_beds(active_allocation.bed_id)
    bed = locked_beds[active_allocation.bed_id]

    if (
        admission.bed_id != bed.pk
        or admission.ward_id != bed.ward_id
        or active_allocation.ward_id != bed.ward_id
    ):
        raise ValidationError(
            "The admission and active bed allocation do not match. "
            "Resolve the allocation inconsistency before discharge."
        )

    discharge_time = timezone.now()

    discharge = Discharge(
        admission=admission,
        discharge_type=discharge_type,
        clinical_summary=clinical_summary.strip(),
        treatment_given=treatment_given.strip(),
        discharge_condition=discharge_condition.strip(),
        medication_instructions=medication_instructions.strip(),
        follow_up_instructions=follow_up_instructions.strip(),
        discharged_by=discharged_by,
        authorized_by=authorized_by,
        discharged_at=discharge_time,
    )
    discharge.save()

    active_allocation.is_active = False
    active_allocation.released_at = discharge_time
    active_allocation.release_reason = (
        f"Patient discharged: {discharge.get_discharge_type_display()}."
    )
    active_allocation.released_by = discharged_by
    active_allocation.save(
        update_fields=[
            "is_active",
            "released_at",
            "release_reason",
            "released_by",
        ]
    )

    bed.status = "AVAILABLE"
    bed.save(update_fields=["status"])

    admission.status = "DISCHARGED"
    admission.discharge_date = discharge_time
    admission.save(
        update_fields=["status", "discharge_date"]
    )

    return discharge


# ============================================================
# NURSING NOTES
# ============================================================

@transaction.atomic
def record_nursing_note(
    *,
    admission_id,
    recorded_by,
    content,
    note_type="PROGRESS",
    title="",
    recorded_at=None,
):
    """
    Record a nursing note against an active inpatient admission.
    """
    _validate_actor(recorded_by)

    if not content or not content.strip():
        raise ValidationError("Nursing note content is required.")

    admission = _get_active_admission(admission_id)

    note = NursingNote(
        admission=admission,
        recorded_by=recorded_by,
        note_type=note_type,
        title=title.strip(),
        content=content.strip(),
        recorded_at=recorded_at or timezone.now(),
    )

    note.full_clean()
    note.save()

    return note


# ============================================================
# PATIENT OBSERVATIONS
# ============================================================

@transaction.atomic
def record_patient_observation(
    *,
    admission_id,
    recorded_by,
    temperature=None,
    blood_pressure="",
    pulse_rate=None,
    respiratory_rate=None,
    oxygen_saturation=None,
    weight=None,
    height=None,
    blood_glucose=None,
    pain_score=None,
    consciousness_level="",
    additional_notes="",
    recorded_at=None,
):
    """
    Record time-stamped inpatient observations.

    Values are validated before saving. Clinical interpretation
    and escalation of abnormal observations must be handled by
    the clinical workflow and staff protocols.
    """
    _validate_actor(recorded_by)

    admission = _get_active_admission(admission_id)

    if temperature is not None and not (
        25 <= temperature <= 45
    ):
        raise ValidationError(
            "Temperature must be between 25 and 45 degrees Celsius."
        )

    if oxygen_saturation is not None and not (
        0 <= oxygen_saturation <= 100
    ):
        raise ValidationError(
            "Oxygen saturation must be between 0 and 100."
        )

    if pain_score is not None and not (
        0 <= pain_score <= 10
    ):
        raise ValidationError(
            "Pain score must be between 0 and 10."
        )

    if pulse_rate is not None and pulse_rate <= 0:
        raise ValidationError("Pulse rate must be greater than zero.")

    if respiratory_rate is not None and respiratory_rate <= 0:
        raise ValidationError(
            "Respiratory rate must be greater than zero."
        )

    for field_name, value in (
        ("Weight", weight),
        ("Height", height),
        ("Blood glucose", blood_glucose),
    ):
        if value is not None and value <= 0:
            raise ValidationError(
                f"{field_name} must be greater than zero."
            )

    observation = PatientObservation(
        admission=admission,
        recorded_by=recorded_by,
        temperature=temperature,
        blood_pressure=blood_pressure.strip(),
        pulse_rate=pulse_rate,
        respiratory_rate=respiratory_rate,
        oxygen_saturation=oxygen_saturation,
        weight=weight,
        height=height,
        blood_glucose=blood_glucose,
        pain_score=pain_score,
        consciousness_level=consciousness_level.strip(),
        additional_notes=additional_notes.strip(),
        recorded_at=recorded_at or timezone.now(),
    )

    observation.full_clean()
    observation.save()

    return observation
