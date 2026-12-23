
from django import forms
from django.contrib.auth import get_user_model

from patients.models import Patient

from .models import (
    AdmissionRequest,
    Bed,
    BedAllocation,
    Discharge,
    NursingNote,
    PatientObservation,
    Ward,
    WardTransfer,
)

User = get_user_model()


class AdmissionRequestForm(forms.ModelForm):
    """Form for requesting admission of an existing patient."""

    class Meta:
        model = AdmissionRequest
        fields = [
            "patient",
            "requested_ward",
            "admission_type",
            "priority",
            "diagnosis",
            "clinical_reason",
            "special_requirements",
        ]

        widgets = {
            "patient": forms.Select(attrs={
                "class": "form-select",
            }),
            "requested_ward": forms.Select(attrs={
                "class": "form-select",
            }),
            "admission_type": forms.Select(attrs={
                "class": "form-select",
            }),
            "priority": forms.Select(attrs={
                "class": "form-select",
            }),
            "diagnosis": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Enter the patient's diagnosis",
            }),
            "clinical_reason": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 4,
                "placeholder": "Explain the clinical reason for admission",
            }),
            "special_requirements": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Enter special care or equipment requirements",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["patient"].queryset = Patient.objects.all().order_by(
            "first_name",
            "last_name",
        )

        self.fields["requested_ward"].queryset = Ward.objects.filter(
            active=True
        ).order_by("name")

        self.fields["requested_ward"].required = False

        for field in self.fields.values():
            field.widget.attrs.setdefault(
                "class",
                "form-control",
            )

    def clean_diagnosis(self):
        diagnosis = self.cleaned_data["diagnosis"].strip()

        if not diagnosis:
            raise forms.ValidationError(
                "An admission diagnosis is required."
            )

        return diagnosis

    def clean_clinical_reason(self):
        reason = self.cleaned_data["clinical_reason"].strip()

        if not reason:
            raise forms.ValidationError(
                "The clinical reason for admission is required."
            )

        return reason


class ReviewAdmissionRequestForm(forms.Form):
    """Form for reviewing an admission request."""

    DECISION_CHOICES = [
        ("APPROVED", "Approve admission"),
        ("WAITING", "Place on waiting list"),
        ("REJECTED", "Reject request"),
    ]

    decision = forms.ChoiceField(
        choices=DECISION_CHOICES,
        widget=forms.Select(attrs={
            "class": "form-select",
        }),
    )

    review_notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 4,
            "placeholder": "Enter review notes",
        }),
    )


class BedAllocationForm(forms.Form):
    """Select an available bed for an approved admission request."""

    bed = forms.ModelChoiceField(
        queryset=Bed.objects.none(),
        empty_label="Select an available bed",
        widget=forms.Select(attrs={
            "class": "form-select",
        }),
    )

    allocation_reason = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 3,
            "placeholder": "Reason for this bed allocation",
        }),
    )

    def __init__(self, *args, admission_request=None, **kwargs):
        super().__init__(*args, **kwargs)

        beds = (
            Bed.objects
            .filter(
                ward__active=True,
                status="AVAILABLE",
            )
            .exclude(
                allocations__is_active=True,
            )
            .select_related("ward")
            .order_by("ward__name", "bed_number")
            .distinct()
        )

        if (
            admission_request
            and admission_request.requested_ward_id
        ):
            beds = beds.filter(
                ward_id=admission_request.requested_ward_id
            )

        self.fields["bed"].queryset = beds



class TransferForm(forms.Form):
    """Form for transferring a patient to another ward or bed."""

    destination_ward = forms.ModelChoiceField(
        queryset=Ward.objects.none(),
        empty_label="Select destination ward",
        widget=forms.Select(attrs={
            "class": "form-select",
        }),
    )

    destination_bed = forms.ModelChoiceField(
        queryset=Bed.objects.none(),
        empty_label="Select destination bed",
        widget=forms.Select(attrs={
            "class": "form-select",
        }),
    )

    transfer_reason = forms.CharField(
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 3,
        }),
    )

    clinical_notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 4,
        }),
    )

    authorized_by = forms.ModelChoiceField(
        queryset=User.objects.none(),
        widget=forms.Select(attrs={
            "class": "form-select",
        }),
        help_text="Select the clinician authorizing the transfer.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["destination_ward"].queryset = (
            Ward.objects.filter(
                active=True
            ).order_by("name")
        )

        self.fields["authorized_by"].queryset = (
            User.objects.filter(
                is_active=True
            ).order_by("username")
        )

        self.fields["destination_bed"].queryset = Bed.objects.none()

        ward_id = None

        if self.is_bound:
            ward_id = self.data.get("destination_ward")
        else:
            ward_id = self.initial.get("destination_ward")

        if ward_id:
            try:
                ward_id = int(ward_id)
            except (TypeError, ValueError):
                ward_id = None

        if ward_id:
            self.fields["destination_bed"].queryset = (
                Bed.objects
                .filter(
                    ward_id=ward_id,
                    ward__active=True,
                    status="AVAILABLE",
                )
                .exclude(
                    allocations__is_active=True,
                )
                .select_related("ward")
                .order_by("bed_number")
                .distinct()
            )

    def clean(self):
        cleaned_data = super().clean()

        ward = cleaned_data.get("destination_ward")
        bed = cleaned_data.get("destination_bed")

        if ward and bed and bed.ward_id != ward.pk:
            self.add_error(
                "destination_bed",
                "The selected bed does not belong to the destination ward.",
            )

        return cleaned_data

    def clean_transfer_reason(self):
        reason = self.cleaned_data["transfer_reason"].strip()

        if not reason:
            raise forms.ValidationError(
                "A transfer reason is required."
            )

        return reason


class DischargeForm(forms.ModelForm):
    """Clinical discharge documentation form."""

    class Meta:
        model = Discharge
        fields = [
            "discharge_type",
            "clinical_summary",
            "treatment_given",
            "discharge_condition",
            "medication_instructions",
            "follow_up_instructions",
        ]

        widgets = {
            "discharge_type": forms.Select(attrs={
                "class": "form-select",
            }),
            "clinical_summary": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 5,
            }),
            "treatment_given": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
            }),
            "discharge_condition": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
            }),
            "medication_instructions": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
            }),
            "follow_up_instructions": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
            }),
        }

    def clean_clinical_summary(self):
        summary = self.cleaned_data["clinical_summary"].strip()

        if not summary:
            raise forms.ValidationError(
                "A clinical discharge summary is required."
            )

        return summary


class NursingNoteForm(forms.ModelForm):
    """Form for recording inpatient nursing notes."""

    class Meta:
        model = NursingNote
        fields = [
            "note_type",
            "title",
            "content",
        ]

        widgets = {
            "note_type": forms.Select(attrs={
                "class": "form-select",
            }),
            "title": forms.TextInput(attrs={
                "class": "form-control",
            }),
            "content": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 5,
            }),
        }

    def clean_content(self):
        content = self.cleaned_data["content"].strip()

        if not content:
            raise forms.ValidationError(
                "Nursing note content is required."
            )

        return content


class PatientObservationForm(forms.ModelForm):
    """Form for recording inpatient observations."""

    class Meta:
        model = PatientObservation
        fields = [
            "temperature",
            "blood_pressure",
            "pulse_rate",
            "respiratory_rate",
            "oxygen_saturation",
            "weight",
            "height",
            "blood_glucose",
            "pain_score",
            "consciousness_level",
            "additional_notes",
        ]

        widgets = {
            "temperature": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.1",
                "placeholder": "°C",
            }),
            "blood_pressure": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. 120/80",
            }),
            "pulse_rate": forms.NumberInput(attrs={
                "class": "form-control",
            }),
            "respiratory_rate": forms.NumberInput(attrs={
                "class": "form-control",
            }),
            "oxygen_saturation": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.01",
                "placeholder": "%",
            }),
            "weight": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.01",
                "placeholder": "kg",
            }),
            "height": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.01",
                "placeholder": "cm",
            }),
            "blood_glucose": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.01",
            }),
            "pain_score": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
                "max": "10",
            }),
            "consciousness_level": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Clinical description",
            }),
            "additional_notes": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 4,
            }),
        }

    def clean_temperature(self):
        value = self.cleaned_data.get("temperature")

        if value is not None and not 25 <= value <= 45:
            raise forms.ValidationError(
                "Temperature must be between 25 and 45 °C."
            )

        return value

    def clean_oxygen_saturation(self):
        value = self.cleaned_data.get("oxygen_saturation")

        if value is not None and not 0 <= value <= 100:
            raise forms.ValidationError(
                "Oxygen saturation must be between 0 and 100."
            )

        return value

    def clean_pain_score(self):
        value = self.cleaned_data.get("pain_score")

        if value is not None and not 0 <= value <= 10:
            raise forms.ValidationError(
                "Pain score must be between 0 and 10."
            )

        return value

    def clean(self):
        cleaned_data = super().clean()

        for field_name in (
            "pulse_rate",
            "respiratory_rate",
            "weight",
            "height",
            "blood_glucose",
        ):
            value = cleaned_data.get(field_name)

            if value is not None and value <= 0:
                self.add_error(
                    field_name,
                    "This value must be greater than zero.",
                )

        return cleaned_data


class WardForm(forms.ModelForm):
    """Form for registering and updating hospital wards."""

    class Meta:
        model = Ward
        fields = [
            "name",
            "ward_type",
            "description",
            "location",
            "active",
        ]

        widgets = {
            "name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Enter ward name",
            }),
            "ward_type": forms.Select(attrs={
                "class": "form-select",
            }),
            "description": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Describe the ward",
            }),
            "location": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. Block A, First Floor",
            }),
            "active": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
        }

    def clean_name(self):
        name = self.cleaned_data["name"].strip()

        if not name:
            raise forms.ValidationError(
                "Ward name is required."
            )

        duplicate = Ward.objects.filter(
            name__iexact=name
        )

        if self.instance.pk:
            duplicate = duplicate.exclude(
                pk=self.instance.pk
            )

        if duplicate.exists():
            raise forms.ValidationError(
                "A ward with this name already exists."
            )

        return name

    def clean_active(self):
        active = self.cleaned_data["active"]

        if not active and self.instance.pk:
            has_occupied_beds = self.instance.beds.filter(
                status="OCCUPIED"
            ).exists()

            has_active_allocations = BedAllocation.objects.filter(
                ward=self.instance,
                is_active=True,
            ).exists()

            has_active_admissions = self.instance.admissions.filter(
                status="ADMITTED"
            ).exists()

            if (
                has_occupied_beds
                or has_active_allocations
                or has_active_admissions
            ):
                raise forms.ValidationError(
                    "This ward cannot be deactivated while it has "
                    "active admissions or occupied beds."
                )

        return active


class BedForm(forms.ModelForm):
    """
    Form for registering and maintaining physical hospital beds.

    Bed occupancy is controlled by admission and discharge services.
    Staff cannot manually assign or release occupied beds here.
    """

    class Meta:
        model = Bed
        fields = [
            "ward",
            "bed_number",
            "bed_type",
            "status",
        ]

        widgets = {
            "ward": forms.Select(attrs={
                "class": "form-select",
            }),
            "bed_number": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. GW-001",
            }),
            "bed_type": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Enter bed type",
            }),
            "status": forms.Select(attrs={
                "class": "form-select",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["ward"].queryset = Ward.objects.filter(
            active=True
        ).order_by("name")

        # New beds start as available.
        if not self.instance.pk:
            self.initial.setdefault("status", "AVAILABLE")

            self.fields["status"].choices = [
                choice
                for choice in self.fields["status"].choices
                if choice[0] != "OCCUPIED"
            ]

        else:
            # Keep the current OCCUPIED value visible when editing
            # an occupied bed, but do not permit manual transitions.
            self.fields["ward"].queryset = Ward.objects.filter(
                pk=self.instance.ward_id
            ) | Ward.objects.filter(
                active=True
            ).order_by("name")

    def clean_bed_number(self):
        bed_number = self.cleaned_data["bed_number"].strip()

        if not bed_number:
            raise forms.ValidationError(
                "Bed number is required."
            )

        ward = self.cleaned_data.get("ward")

        if ward:
            duplicate = Bed.objects.filter(
                ward=ward,
                bed_number__iexact=bed_number,
            )

            if self.instance.pk:
                duplicate = duplicate.exclude(
                    pk=self.instance.pk
                )

            if duplicate.exists():
                raise forms.ValidationError(
                    "This bed number already exists in the selected ward."
                )

        return bed_number

    def clean(self):
        cleaned_data = super().clean()

        ward = cleaned_data.get("ward")
        status = cleaned_data.get("status")

        if not ward or not status:
            return cleaned_data

        if not ward.active:
            self.add_error(
                "ward",
                "Beds can only be registered in active wards."
            )

        if not self.instance.pk:
            if status == "OCCUPIED":
                self.add_error(
                    "status",
                    "A new bed cannot be registered as occupied."
                )

            return cleaned_data

        current_status = self.instance.status

        has_active_allocation = self.instance.allocations.filter(
            is_active=True
        ).exists()

        # Never manually change an occupied bed's status.
        if (
            current_status == "OCCUPIED"
            and status != "OCCUPIED"
        ):
            self.add_error(
                "status",
                "An occupied bed can only be released through "
                "the patient discharge or transfer workflow."
            )

        # Never manually mark an available or maintenance bed occupied.
        if (
            current_status != "OCCUPIED"
            and status == "OCCUPIED"
        ):
            self.add_error(
                "status",
                "Bed occupancy must be recorded through patient admission."
            )

        # Protect beds with active allocations.
        if has_active_allocation:
            if ward.pk != self.instance.ward_id:
                self.add_error(
                    "ward",
                    "A bed with an active allocation cannot be moved "
                    "to another ward."
                )

            if status != current_status:
                self.add_error(
                    "status",
                    "A bed with an active allocation cannot have "
                    "its status changed manually."
                )

        if (
            status == "AVAILABLE"
            and has_active_allocation
        ):
            self.add_error(
                "status",
                "A bed with an active allocation cannot be made available."
            )

        return cleaned_data


class BedRegistrationForm(forms.ModelForm):
    """Register a physical bed under an existing ward."""

    class Meta:
        model = Bed
        fields = [
            "bed_number",
            "bed_type",
        ]

        widgets = {
            "bed_number": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. MW-001",
            }),
            "bed_type": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. Standard, ICU, Paediatric",
            }),
        }

        labels = {
            "bed_number": "Bed number",
            "bed_type": "Bed type",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["bed_type"].initial = (
            self.instance.bed_type if self.instance.pk else "Standard"
        )

    def clean_bed_number(self):
        bed_number = self.cleaned_data["bed_number"].strip()

        if not bed_number:
            raise forms.ValidationError(
                "A bed number is required."
            )

        return bed_number

    def clean_bed_type(self):
        bed_type = self.cleaned_data["bed_type"].strip()

        if not bed_type:
            raise forms.ValidationError(
                "A bed type is required."
            )

        return bed_type


class BedUpdateForm(forms.ModelForm):
    """
    Edit descriptive bed information.

    Ward and occupancy status are deliberately excluded.
    """

    class Meta:
        model = Bed
        fields = [
            "bed_number",
            "bed_type",
        ]

        widgets = {
            "bed_number": forms.TextInput(attrs={
                "class": "form-control",
            }),
            "bed_type": forms.TextInput(attrs={
                "class": "form-control",
            }),
        }

    def clean_bed_number(self):
        bed_number = self.cleaned_data["bed_number"].strip()

        if (
            self.instance.pk
            and bed_number != self.instance.bed_number
            and (
                self.instance.allocations.exists()
                or self.instance.admissions.exists()
                or self.instance.transfers_from.exists()
                or self.instance.transfers_to.exists()
            )
        ):
            raise forms.ValidationError(
                "The bed number cannot be changed because this bed "
                "has admission, allocation or transfer history."
            )

        return bed_number
