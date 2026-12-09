from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import (
    AdmissionRequestForm,
    BedAllocationForm,
    BedRegistrationForm,
    BedUpdateForm,
    DischargeForm,
    NursingNoteForm,
    PatientObservationForm,
    ReviewAdmissionRequestForm,
    TransferForm,
    WardForm,
)

from .models import (
    Admission,
    AdmissionRequest,
    Bed,
    BedAllocation,
    Discharge,
    NursingNote,
    PatientObservation,
    Ward,
)

from .services import (
    admit_patient,
    create_admission_request,
    discharge_patient,
    record_nursing_note,
    record_patient_observation,
    review_admission_request,
    transfer_patient,
)
# ============================================================
# PERMISSION AND ERROR HELPERS
# ============================================================

def _require_permissions(user, *permissions):
    """
    Require all listed Django permissions.

    Superusers are allowed to perform all operations.
    Other users must have every permission explicitly assigned.
    """
    if user.is_superuser:
        return

    if not user.has_perms(permissions):
        raise PermissionDenied(
            "You do not have permission to perform this operation."
        )


def _service_error_message(exception):
    """
    Convert Django ValidationError into a readable message.
    """
    if hasattr(exception, "messages"):
        return " ".join(exception.messages)

    return str(exception)


# ============================================================
# WARD DASHBOARD
# ============================================================

@login_required
def ward_dashboard(request):
    """
    Main Ward Management dashboard.

    Retains the original dashboard functionality while adding
    admission requests and allocation statistics.
    """
    wards = (
        Ward.objects
        .filter(active=True)
        .annotate(
            bed_count=Count("beds", distinct=True),
            occupied_count=Count(
                "beds",
                filter=Q(beds__status="OCCUPIED"),
                distinct=True,
            ),
            available_count=Count(
                "beds",
                filter=Q(beds__status="AVAILABLE"),
                distinct=True,
            ),
        )
        .order_by("name")
    )

    context = {
        "wards": wards,
        "total_wards": Ward.objects.filter(active=True).count(),
        "total_beds": Bed.objects.count(),
        "occupied_beds": Bed.objects.filter(
            status="OCCUPIED"
        ).count(),
        "available_beds": Bed.objects.filter(
            status="AVAILABLE"
        ).count(),
        "maintenance_beds": Bed.objects.filter(
            status="MAINTENANCE"
        ).count(),
        "active_admissions": Admission.objects.filter(
            status="ADMITTED"
        ).count(),
        "pending_requests": AdmissionRequest.objects.filter(
            status="REQUESTED"
        ).count(),
        "waiting_requests": AdmissionRequest.objects.filter(
            status="WAITING"
        ).count(),
        "recent_admissions": (
            Admission.objects
            .filter(status="ADMITTED")
            .select_related("patient", "ward", "bed")
            .order_by("-admission_date")[:10]
        ),
        "recent_requests": (
            AdmissionRequest.objects
            .exclude(status__in=["CANCELLED", "REJECTED"])
            .select_related("patient", "requested_ward", "recommended_by")
            .order_by("-requested_at")[:10]
        ),
    }

    return render(
        request,
        "wards/dashboard.html",
        context,
    )


# ============================================================
# ADMISSION REQUESTS
# ============================================================

@login_required
def admission_request_list(request):
    _require_permissions(
        request.user,
        "wards.view_admissionrequest",
    )

    requests = (
        AdmissionRequest.objects
        .select_related(
            "patient",
            "recommended_by",
            "requested_ward",
            "reviewed_by",
        )
        .order_by("-requested_at")
    )

    status = request.GET.get("status")

    valid_statuses = {
        choice[0]
        for choice in AdmissionRequest.STATUS_CHOICES
    }

    if status in valid_statuses:
        requests = requests.filter(status=status)

    context = {
        "admission_requests": requests,
        "selected_status": status,
        "status_choices": AdmissionRequest.STATUS_CHOICES,
    }

    return render(
        request,
        "wards/admission_request_list.html",
        context,
    )


@login_required
def admission_request_create(request):
    _require_permissions(
        request.user,
        "wards.add_admissionrequest",
    )

    if request.method == "POST":
        form = AdmissionRequestForm(request.POST)

        if form.is_valid():
            data = form.cleaned_data

            try:
                admission_request = create_admission_request(
                    patient_id=data["patient"].pk,
                    recommended_by=request.user,
                    requested_ward_id=(
                        data["requested_ward"].pk
                        if data["requested_ward"]
                        else None
                    ),
                    admission_type=data["admission_type"],
                    priority=data["priority"],
                    diagnosis=data["diagnosis"],
                    clinical_reason=data["clinical_reason"],
                    special_requirements=data[
                        "special_requirements"
                    ],
                )

                messages.success(
                    request,
                    "Admission request created successfully.",
                )

                return redirect(
                    "wards:admission_request_detail",
                    pk=admission_request.pk,
                )

            except ValidationError as exc:
                messages.error(
                    request,
                    _service_error_message(exc),
                )
    else:
        form = AdmissionRequestForm()

    return render(
        request,
        "wards/admission_request_form.html",
        {"form": form},
    )


@login_required
def admission_request_detail(request, pk):
    _require_permissions(
        request.user,
        "wards.view_admissionrequest",
    )

    admission_request = get_object_or_404(
        AdmissionRequest.objects.select_related(
            "patient",
            "recommended_by",
            "requested_ward",
            "reviewed_by",
        ),
        pk=pk,
    )

    return render(
        request,
        "wards/admission_request_detail.html",
        {
            "admission_request": admission_request,
        },
    )


@login_required
def admission_request_review(request, pk):
    _require_permissions(
        request.user,
        "wards.change_admissionrequest",
    )

    admission_request = get_object_or_404(
        AdmissionRequest,
        pk=pk,
    )

    if request.method == "POST":
        form = ReviewAdmissionRequestForm(request.POST)

        if form.is_valid():
            try:
                review_admission_request(
                    request_id=admission_request.pk,
                    reviewed_by=request.user,
                    decision=form.cleaned_data["decision"],
                    review_notes=form.cleaned_data["review_notes"],
                )

                messages.success(
                    request,
                    "Admission request reviewed successfully.",
                )

                return redirect(
                    "wards:admission_request_detail",
                    pk=admission_request.pk,
                )

            except ValidationError as exc:
                messages.error(
                    request,
                    _service_error_message(exc),
                )
    else:
        form = ReviewAdmissionRequestForm()

    return render(
        request,
        "wards/admission_request_review.html",
        {
            "form": form,
            "admission_request": admission_request,
        },
    )


@login_required
def admission_request_allocate(request, pk):
    _require_permissions(
        request.user,
        "wards.add_admission",
        "wards.add_bedallocation",
        "wards.change_admissionrequest",
        "wards.change_bed",
    )

    admission_request = get_object_or_404(
        AdmissionRequest.objects.select_related(
            "patient",
            "requested_ward",
        ),
        pk=pk,
    )

    if request.method == "POST":
        form = BedAllocationForm(
            request.POST,
            admission_request=admission_request,
        )

        if form.is_valid():
            try:
                admission = admit_patient(
                    admission_request_id=admission_request.pk,
                    bed_id=form.cleaned_data["bed"].pk,
                    admitted_by=request.user,
                    allocation_reason=form.cleaned_data[
                        "allocation_reason"
                    ],
                )

                messages.success(
                    request,
                    "Patient admitted and bed allocated successfully.",
                )

                return redirect(
                    "wards:admission_detail",
                    pk=admission.pk,
                )

            except ValidationError as exc:
                messages.error(
                    request,
                    _service_error_message(exc),
                )
    else:
        form = BedAllocationForm(
            admission_request=admission_request,
        )

    return render(
        request,
        "wards/admission_allocate.html",
        {
            "form": form,
            "admission_request": admission_request,
        },
    )


# ============================================================
# INPATIENT ADMISSIONS
# ============================================================

@login_required
def admission_list(request):
    _require_permissions(
        request.user,
        "wards.view_admission",
    )

    admissions = (
        Admission.objects
        .select_related("patient", "ward", "bed")
        .order_by("-admission_date")
    )

    status = request.GET.get("status")

    valid_statuses = {
        choice[0]
        for choice in Admission.STATUS_CHOICES
    }

    if status in valid_statuses:
        admissions = admissions.filter(status=status)

    context = {
        "admissions": admissions,
        "selected_status": status,
        "status_choices": Admission.STATUS_CHOICES,
    }

    return render(
        request,
        "wards/admission_list.html",
        context,
    )


@login_required
def admission_detail(request, pk):
    _require_permissions(
        request.user,
        "wards.view_admission",
    )

    admission = get_object_or_404(
        Admission.objects
        .select_related("patient", "ward", "bed")
        .prefetch_related(
            "bed_allocations",
            "transfers",
            "nursing_notes",
            "observations",
        ),
        pk=pk,
    )

    context = {
        "admission": admission,
        "allocations": admission.bed_allocations.all(),
        "transfers": admission.transfers.select_related(
            "from_ward",
            "from_bed",
            "to_ward",
            "to_bed",
            "authorized_by",
            "transferred_by",
        ),
        "nursing_notes": admission.nursing_notes.select_related(
            "recorded_by"
        ),
        "observations": admission.observations.select_related(
            "recorded_by"
        ),
        "discharge": getattr(
            admission,
            "discharge_record",
            None,
        ),
    }

    return render(
        request,
        "wards/admission_detail.html",
        context,
    )


# ============================================================
# PATIENT TRANSFERS
# ============================================================

@login_required
def admission_transfer(request, pk):
    _require_permissions(
        request.user,
        "wards.add_wardtransfer",
        "wards.change_admission",
        "wards.change_bedallocation",
        "wards.change_bed",
    )

    admission = get_object_or_404(
        Admission.objects.select_related(
            "patient",
            "ward",
            "bed",
        ),
        pk=pk,
    )

    if request.method == "POST":
        form = TransferForm(request.POST)

        if form.is_valid():
            try:
                transfer = transfer_patient(
                    admission_id=admission.pk,
                    destination_bed_id=(
                        form.cleaned_data["destination_bed"].pk
                    ),
                    transfer_reason=form.cleaned_data[
                        "transfer_reason"
                    ],
                    clinical_notes=form.cleaned_data[
                        "clinical_notes"
                    ],
                    authorized_by=form.cleaned_data["authorized_by"],
                    transferred_by=request.user,
                )

                messages.success(
                    request,
                    "Patient transferred successfully.",
                )

                return redirect(
                    "wards:admission_detail",
                    pk=transfer.admission_id,
                )

            except ValidationError as exc:
                messages.error(
                    request,
                    _service_error_message(exc),
                )
    else:
        form = TransferForm()

    return render(
        request,
        "wards/admission_transfer.html",
        {
            "form": form,
            "admission": admission,
        },
    )


# ============================================================
# NURSING NOTES
# ============================================================

@login_required
def nursing_note_create(request, admission_id):
    _require_permissions(
        request.user,
        "wards.add_nursingnote",
    )

    admission = get_object_or_404(
        Admission,
        pk=admission_id,
        status="ADMITTED",
    )

    if request.method == "POST":
        form = NursingNoteForm(request.POST)

        if form.is_valid():
            try:
                record_nursing_note(
                    admission_id=admission.pk,
                    recorded_by=request.user,
                    note_type=form.cleaned_data["note_type"],
                    title=form.cleaned_data["title"],
                    content=form.cleaned_data["content"],
                )

                messages.success(
                    request,
                    "Nursing note recorded successfully.",
                )

                return redirect(
                    "wards:admission_detail",
                    pk=admission.pk,
                )

            except ValidationError as exc:
                messages.error(
                    request,
                    _service_error_message(exc),
                )
    else:
        form = NursingNoteForm()

    return render(
        request,
        "wards/nursing_note_form.html",
        {
            "form": form,
            "admission": admission,
        },
    )


# ============================================================
# PATIENT OBSERVATIONS
# ============================================================

@login_required
def patient_observation_create(request, admission_id):
    _require_permissions(
        request.user,
        "wards.add_patientobservation",
    )

    admission = get_object_or_404(
        Admission,
        pk=admission_id,
        status="ADMITTED",
    )

    if request.method == "POST":
        form = PatientObservationForm(request.POST)

        if form.is_valid():
            try:
                record_patient_observation(
                    admission_id=admission.pk,
                    recorded_by=request.user,
                    **form.cleaned_data,
                )

                messages.success(
                    request,
                    "Patient observations recorded successfully.",
                )

                return redirect(
                    "wards:admission_detail",
                    pk=admission.pk,
                )

            except ValidationError as exc:
                messages.error(
                    request,
                    _service_error_message(exc),
                )
    else:
        form = PatientObservationForm()

    return render(
        request,
        "wards/patient_observation_form.html",
        {
            "form": form,
            "admission": admission,
        },
    )


# ============================================================
# CLINICAL DISCHARGE
# ============================================================

@login_required
def admission_discharge(request, pk):
    _require_permissions(
        request.user,
        "wards.add_discharge",
        "wards.change_admission",
        "wards.change_bedallocation",
        "wards.change_bed",
    )

    admission = get_object_or_404(
        Admission.objects.select_related(
            "patient",
            "ward",
            "bed",
        ),
        pk=pk,
        status="ADMITTED",
    )

    if request.method == "POST":
        form = DischargeForm(request.POST)

        if form.is_valid():
            try:
                discharge = discharge_patient(
                    admission_id=admission.pk,
                    discharge_type=form.cleaned_data[
                        "discharge_type"
                    ],
                    clinical_summary=form.cleaned_data[
                        "clinical_summary"
                    ],
                    treatment_given=form.cleaned_data[
                        "treatment_given"
                    ],
                    discharge_condition=form.cleaned_data[
                        "discharge_condition"
                    ],
                    medication_instructions=form.cleaned_data[
                        "medication_instructions"
                    ],
                    follow_up_instructions=form.cleaned_data[
                        "follow_up_instructions"
                    ],
                    discharged_by=request.user,
                    authorized_by=request.user,
                )

                messages.success(
                    request,
                    "Patient discharged and bed released successfully.",
                )

                return redirect(
                    "wards:admission_detail",
                    pk=discharge.admission_id,
                )

            except ValidationError as exc:
                messages.error(
                    request,
                    _service_error_message(exc),
                )
    else:
        form = DischargeForm()

    return render(
        request,
        "wards/admission_discharge.html",
        {
            "form": form,
            "admission": admission,
        },
    )

from django.db import IntegrityError


@login_required
def bed_list(request):
    """Display registered beds with optional ward and status filters."""

    _require_permissions(request.user, "wards.view_bed")

    beds = Bed.objects.select_related("ward").order_by(
        "ward__name",
        "bed_number",
    )

    selected_ward = request.GET.get("ward", "").strip()
    selected_status = request.GET.get("status", "").strip()

    if selected_ward:
        beds = beds.filter(ward_id=selected_ward)

    valid_statuses = {
        choice[0] for choice in Bed.STATUS_CHOICES
    }

    if selected_status in valid_statuses:
        beds = beds.filter(status=selected_status)
    else:
        selected_status = ""

    context = {
        "beds": beds,
        "wards": Ward.objects.filter(active=True).order_by("name"),
        "selected_ward": selected_ward,
        "selected_status": selected_status,
        "status_choices": Bed.STATUS_CHOICES,
        "total_beds": beds.count(),
        "available_beds": beds.filter(status="AVAILABLE").count(),
        "occupied_beds": beds.filter(status="OCCUPIED").count(),
        "maintenance_beds": beds.filter(status="MAINTENANCE").count(),
    }

    return render(
        request,
        "wards/bed_list.html",
        context,
    )


@login_required
def bed_register(request, ward_id):
    """Register a new physical bed in an existing ward."""

    _require_permissions(
        request.user,
        "wards.add_bed",
        "wards.view_ward",
    )

    ward = get_object_or_404(
        Ward,
        pk=ward_id,
        active=True,
    )

    if request.method == "POST":
        form = BedRegistrationForm(request.POST)

        if form.is_valid():
            bed_number = form.cleaned_data["bed_number"]

            if Bed.objects.filter(
                ward=ward,
                bed_number=bed_number,
            ).exists():
                form.add_error(
                    "bed_number",
                    "This bed number is already registered in this ward.",
                )
            else:
                try:
                    bed = form.save(commit=False)
                    bed.ward = ward
                    bed.status = "AVAILABLE"
                    bed.full_clean()
                    bed.save()

                    messages.success(
                        request,
                        f"Bed {bed.bed_number} was successfully registered "
                        f"in {ward.name}.",
                    )

                    return redirect("wards:bed_list")

                except IntegrityError:
                    form.add_error(
                        "bed_number",
                        "This bed number already exists in this ward.",
                    )

                except ValidationError as exc:
                    form.add_error(None, _service_error_message(exc))

    else:
        form = BedRegistrationForm()

    return render(
        request,
        "wards/bed_register.html",
        {
            "form": form,
            "ward": ward,
        },
    )


@login_required
def bed_edit(request, pk):
    """Edit bed identification details without changing its occupancy."""

    _require_permissions(
        request.user,
        "wards.change_bed",
    )

    bed = get_object_or_404(
        Bed.objects.select_related("ward"),
        pk=pk,
    )

    if request.method == "POST":
        form = BedUpdateForm(request.POST, instance=bed)

        if form.is_valid():
            bed_number = form.cleaned_data["bed_number"]

            duplicate = Bed.objects.filter(
                ward=bed.ward,
                bed_number=bed_number,
            ).exclude(pk=bed.pk).exists()

            if duplicate:
                form.add_error(
                    "bed_number",
                    "This bed number is already registered in this ward.",
                )
            else:
                try:
                    form.save()

                    messages.success(
                        request,
                        f"Bed {bed.bed_number} was updated successfully.",
                    )

                    return redirect("wards:bed_list")

                except IntegrityError:
                    form.add_error(
                        "bed_number",
                        "This bed number already exists in this ward.",
                    )

    else:
        form = BedUpdateForm(instance=bed)

    return render(
        request,
        "wards/bed_edit.html",
        {
            "form": form,
            "bed": bed,
        },
    )

# ============================================================
# WARD REGISTRATION AND MANAGEMENT
# ============================================================

@login_required
def ward_list(request):
    """Display registered wards, including inactive wards."""

    _require_permissions(
        request.user,
        "wards.view_ward",
    )

    wards = (
        Ward.objects
        .annotate(
            bed_count=Count("beds", distinct=True),
            occupied_count=Count(
                "beds",
                filter=Q(beds__status="OCCUPIED"),
                distinct=True,
            ),
            available_count=Count(
                "beds",
                filter=Q(beds__status="AVAILABLE"),
                distinct=True,
            ),
        )
        .order_by("name")
    )

    context = {
        "wards": wards,
        "total_wards": wards.count(),
        "active_wards": wards.filter(active=True).count(),
        "inactive_wards": wards.filter(active=False).count(),
    }

    return render(
        request,
        "wards/ward_list.html",
        context,
    )


@login_required
def ward_create(request):
    """Register a new hospital ward."""

    _require_permissions(
        request.user,
        "wards.add_ward",
    )

    if request.method == "POST":
        form = WardForm(request.POST)

        if form.is_valid():
            try:
                ward = form.save()

                messages.success(
                    request,
                    f"{ward.name} was registered successfully.",
                )

                return redirect("wards:ward_list")

            except IntegrityError:
                form.add_error(
                    "name",
                    "A ward with this name already exists.",
                )
    else:
        form = WardForm()

    return render(
        request,
        "wards/ward_form.html",
        {
            "form": form,
            "page_title": "Register Ward",
            "submit_label": "Register Ward",
        },
    )


@login_required
def ward_edit(request, pk):
    """Update an existing ward without deleting its history."""

    _require_permissions(
        request.user,
        "wards.change_ward",
    )

    ward = get_object_or_404(
        Ward,
        pk=pk,
    )

    if request.method == "POST":
        form = WardForm(
            request.POST,
            instance=ward,
        )

        if form.is_valid():
            try:
                ward = form.save()

                messages.success(
                    request,
                    f"{ward.name} was updated successfully.",
                )

                return redirect("wards:ward_list")

            except IntegrityError:
                form.add_error(
                    "name",
                    "A ward with this name already exists.",
                )
    else:
        form = WardForm(instance=ward)

    return render(
        request,
        "wards/ward_form.html",
        {
            "form": form,
            "ward": ward,
            "page_title": "Edit Ward",
            "submit_label": "Save Changes",
        },
    )
