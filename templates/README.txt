MediCare HMS - Ward templates
=============================

Install:
1. Copy the entire "wards" directory into your Django app's existing:
   wards/templates/wards/
2. Keep your existing Python files and migrations.
3. Ensure APP_DIRS=True in TEMPLATES (or that wards/templates is included in template loaders).
4. Run:
      python manage.py check
      python manage.py runserver

Templates included:
- base_wards.html
- dashboard.html
- ward_dashboard.html (compatibility alias)
- admission_request_list.html
- admission_request_form.html
- admission_request_detail.html
- admission_request_review.html
- admission_allocate.html
- admission_list.html
- admission_detail.html
- admission_transfer.html
- nursing_note_form.html
- patient_observation_form.html
- admission_discharge.html

Important integration notes:
- These templates use the URL names described in the current Ward workflow:
  wards:dashboard, admission_request_list, admission_request_create,
  admission_request_detail, admission_request_review, admission_request_allocate,
  admission_list, admission_detail, admission_transfer,
  nursing_note_create, patient_observation_create, admission_discharge.
- The base layout uses patients:patient_list and consultations:consultation_dashboard
  for sidebar shortcuts. If your consultation URL name differs, update that one link.
- Templates expect common context names: wards, admission_requests (or requests),
  admission_request, admissions, admission, observations, nursing_notes, transfers,
  discharge, form, total_wards, total_beds, occupied_beds, available_beds,
  active_admissions.
- The templates are frontend files only. They do not grant permissions, authorize
  clinical decisions, or replace validation in forms/services/views.
- Review the context variable names in your actual wards/views.py. If they differ,
  adjust the template variable names or update the view context.
- The base layout is self-contained because the project has not yet established a
  shared base.html. Once your existing global base template is ready, the Ward
  templates can be switched to extend it to share the exact hospital-wide header,
  sidebar, notification bell and access controls.
