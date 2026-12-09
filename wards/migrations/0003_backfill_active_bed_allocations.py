
from django.db import migrations


def backfill_active_bed_allocations(apps, schema_editor):
    Admission = apps.get_model("wards", "Admission")
    Bed = apps.get_model("wards", "Bed")
    BedAllocation = apps.get_model("wards", "BedAllocation")

    database = schema_editor.connection.alias

    admissions = list(
        Admission.objects.using(database)
        .filter(status="ADMITTED")
        .order_by("id")
    )

    # Prevent multiple active admissions from claiming the same bed.
    bed_counts = {}
    patient_counts = {}

    for admission in admissions:
        bed_counts[admission.bed_id] = (
            bed_counts.get(admission.bed_id, 0) + 1
        )
        patient_counts[admission.patient_id] = (
            patient_counts.get(admission.patient_id, 0) + 1
        )

    duplicate_beds = [
        bed_id for bed_id, count in bed_counts.items()
        if count > 1
    ]

    duplicate_patients = [
        patient_id for patient_id, count in patient_counts.items()
        if count > 1
    ]

    if duplicate_beds or duplicate_patients:
        raise RuntimeError(
            "Cannot backfill Ward bed allocations. Existing active "
            "admissions contain conflicts. "
            f"Duplicate bed IDs: {duplicate_beds}. "
            f"Duplicate patient IDs: {duplicate_patients}. "
            "Resolve the conflicting records before retrying."
        )

    occupied_bed_ids = [
        admission.bed_id for admission in admissions
    ]

    # A bed cannot simultaneously be under maintenance and occupied.
    maintenance_beds = list(
        Bed.objects.using(database)
        .filter(
            pk__in=occupied_bed_ids,
            status="MAINTENANCE",
        )
        .values_list("pk", flat=True)
    )

    if maintenance_beds:
        raise RuntimeError(
            "Cannot backfill Ward allocations because these beds are "
            f"marked MAINTENANCE: {maintenance_beds}. "
            "Resolve these records before retrying."
        )

    # Avoid duplicating allocations if some records already exist.
    existing_active_admissions = set(
        BedAllocation.objects.using(database)
        .filter(is_active=True)
        .values_list("admission_id", flat=True)
    )

    new_allocations = []

    for admission in admissions:
        if admission.pk in existing_active_admissions:
            continue

        new_allocations.append(
            BedAllocation(
                admission_id=admission.pk,
                ward_id=admission.ward_id,
                bed_id=admission.bed_id,
                allocated_at=admission.admission_date,
                allocation_reason=(
                    "Historical allocation migrated from existing "
                    "admission record."
                ),
                is_active=True,
            )
        )

    if new_allocations:
        BedAllocation.objects.using(database).bulk_create(
            new_allocations,
            batch_size=500,
        )

    # Synchronize existing bed status with active admissions.
    if occupied_bed_ids:
        Bed.objects.using(database).filter(
            pk__in=occupied_bed_ids
        ).update(status="OCCUPIED")


def reverse_backfill_active_bed_allocations(apps, schema_editor):
    """
    Preserve historical allocation records during migration reversal.

    The reverse operation intentionally does not delete clinical
    allocation history or change existing bed statuses.
    """
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("wards", "0002_admissionrequest_bedallocation_discharge_nursingnote_and_more"),
    ]

    operations = [
        migrations.RunPython(
            backfill_active_bed_allocations,
            reverse_backfill_active_bed_allocations,
        ),
    ]
