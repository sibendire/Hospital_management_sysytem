import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import (
    Department,
    DepartmentAssignment,
    StaffProfile,
    DEPARTMENT_ROLE_RULES,
)




User = get_user_model()


class StaffRegistrationForm(UserCreationForm):

    first_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(
            attrs={"placeholder": "First name"}
        ),
    )

    last_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(
            attrs={"placeholder": "Last name"}
        ),
    )

    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(
            attrs={"placeholder": "Work email address"}
        ),
    )

    employee_number = forms.CharField(
        required=False,
        max_length=50,
    )

    phone_number = forms.CharField(
        required=False,
        max_length=20,
    )

    job_title = forms.CharField(
        required=False,
        max_length=100,
    )

    department = forms.ModelChoiceField(
        queryset=Department.objects.none(),
        empty_label="Select department",
    )

    role = forms.ChoiceField(
        choices=DepartmentAssignment.Role.choices,
    )

    class Meta:
        model = User
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
            "password1",
            "password2",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["department"].queryset = (
            Department.objects.filter(
                is_active=True
            ).order_by("name")
        )

        self.fields["username"].widget.attrs.update({
            "placeholder": "Username",
            "autocomplete": "username",
        })

        self.fields["password1"].widget.attrs.update({
            "autocomplete": "new-password",
        })

        self.fields["password2"].widget.attrs.update({
            "autocomplete": "new-password",
        })

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip()

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "An account with this email address already exists."
            )

        return email

    def clean_employee_number(self):
        employee_number = (
            self.cleaned_data.get("employee_number") or ""
        ).strip()

        if not employee_number:
            return None

        if StaffProfile.objects.filter(
            employee_number__iexact=employee_number
        ).exists():
            raise forms.ValidationError(
                "This employee number is already in use."
            )

        return employee_number

    def clean_phone_number(self):
        return (
            self.cleaned_data.get("phone_number") or ""
        ).strip()

    def clean_job_title(self):
        return (
            self.cleaned_data.get("job_title") or ""
        ).strip()

    def clean(self):
        cleaned_data = super().clean()

        department = cleaned_data.get("department")
        role = cleaned_data.get("role")

        if department and role:
            allowed_roles = DEPARTMENT_ROLE_RULES.get(
                department.code.strip().upper()
            )

            if allowed_roles and role not in allowed_roles:
                self.add_error(
                    "role",
                    "This role is not appropriate for the selected department.",
                )

        return cleaned_data


class StaffUserUpdateForm(forms.ModelForm):

    class Meta:
        model = User
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
        ]

    def clean_email(self):
        email = (
            self.cleaned_data.get("email") or ""
        ).strip()

        if not email:
            raise forms.ValidationError(
                "Email address is required."
            )

        existing = User.objects.filter(
            email__iexact=email
        ).exclude(
            pk=self.instance.pk
        )

        if existing.exists():
            raise forms.ValidationError(
                "Another account already uses this email address."
            )

        return email


class StaffProfileUpdateForm(forms.ModelForm):

    class Meta:
        model = StaffProfile
        fields = [
            "employee_number",
            "phone_number",
            "job_title",
        ]

    def clean_employee_number(self):
        employee_number = (
            self.cleaned_data.get("employee_number") or ""
        ).strip()

        if not employee_number:
            return None

        existing = StaffProfile.objects.filter(
            employee_number__iexact=employee_number
        ).exclude(
            pk=self.instance.pk
        )

        if existing.exists():
            raise forms.ValidationError(
                "This employee number is already in use."
            )

        return employee_number

    def clean_phone_number(self):
        return (
            self.cleaned_data.get("phone_number") or ""
        ).strip()

    def clean_job_title(self):
        return (
            self.cleaned_data.get("job_title") or ""
        ).strip()


class DepartmentAssignmentForm(forms.Form):

    department = forms.ModelChoiceField(
        queryset=Department.objects.none(),
        empty_label="Select department",
    )

    role = forms.ChoiceField(
        choices=DepartmentAssignment.Role.choices,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["department"].queryset = (
            Department.objects.filter(
                is_active=True
            ).order_by("name")
        )

    def clean(self):
        cleaned_data = super().clean()

        department = cleaned_data.get("department")
        role = cleaned_data.get("role")

        if department and role:
            allowed_roles = DEPARTMENT_ROLE_RULES.get(
                department.code.strip().upper()
            )

            if allowed_roles and role not in allowed_roles:
                self.add_error(
                    "role",
                    "This role is not appropriate for the selected department.",
                )

        return cleaned_data


        import re


class DepartmentForm(forms.ModelForm):

    class Meta:
        model = Department
        fields = [
            "name",
            "code",
            "description",
            "is_active",
        ]

        widgets = {
            "name": forms.TextInput(attrs={
                "placeholder": "Enter department name",
                "class": "form-control",
            }),
            "code": forms.TextInput(attrs={
                "placeholder": "e.g. LABORATORY",
                "class": "form-control",
            }),
            "description": forms.Textarea(attrs={
                "rows": 4,
                "placeholder": "Department description",
                "class": "form-control",
            }),
            "is_active": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if self.instance and self.instance.pk:
            self.fields["code"].disabled = True

    def clean_name(self):
        name = self.cleaned_data.get("name", "").strip()

        if not name:
            raise forms.ValidationError(
                "Department name is required."
            )

        existing = Department.objects.filter(
            name__iexact=name
        )

        if self.instance and self.instance.pk:
            existing = existing.exclude(pk=self.instance.pk)

        if existing.exists():
            raise forms.ValidationError(
                "A department with this name already exists."
            )

        return name

    def clean_code(self):
        code = self.cleaned_data.get("code", "").strip().upper()

        if not code:
            raise forms.ValidationError(
                "Department code is required."
            )

        if not re.fullmatch(r"[A-Z0-9_]+", code):
            raise forms.ValidationError(
                "Use only uppercase letters, numbers and underscores."
            )

        existing = Department.objects.filter(
            code__iexact=code
        )

        if self.instance and self.instance.pk:
            existing = existing.exclude(pk=self.instance.pk)

        if existing.exists():
            raise forms.ValidationError(
                "This department code is already registered."
            )

        return code
