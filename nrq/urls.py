from django.urls import path

from . import views

urlpatterns = [
    # Public marketing / demo entry
    path("", views.landing, name="landing"),
    path("pricing/", views.pricing, name="pricing"),
    path("demo/login/<str:role>/", views.demo_login, name="demo_login"),
    path("demo/scenario/", views.demo_scenario, name="demo_scenario"),

    # App
    path("dashboard/", views.dashboard, name="dashboard"),
    path("reports/", views.reports, name="reports"),
    path("settings/", views.settings_page, name="settings_page"),

    # Patients
    path("patients/", views.patient_list, name="patient_list"),
    path("patients/new/", views.patient_create, name="patient_create"),
    path("patients/<int:pk>/", views.patient_detail, name="patient_detail"),
    path("patients/<int:pk>/edit/", views.patient_edit, name="patient_edit"),
    path("patients/<int:pk>/screen/", views.new_screening, name="new_screening"),

    # Screenings
    path("screen/", views.screening_start, name="screening_start"),
    path("screenings/<int:pk>/", views.screening_result, name="screening_result"),
    path("screenings/<int:pk>/pdf/", views.screening_pdf, name="screening_pdf"),
    path("screenings/<int:pk>/json/", views.screening_json, name="screening_json"),

    # Referrals
    path("referrals/", views.referral_queue, name="referral_queue"),
    path("referrals/<int:pk>/", views.referral_detail, name="referral_detail"),
    path("referrals/<int:pk>/update/", views.referral_update, name="referral_update"),
    path("referrals/<int:pk>/assign-self/", views.referral_assign_self, name="referral_assign_self"),
    path("referrals/<int:pk>/note/", views.referral_add_note, name="referral_add_note"),
    path("referrals/<int:pk>/close/", views.referral_close, name="referral_close"),

    # Tasks
    path("tasks/", views.task_list, name="task_list"),
    path("tasks/new/", views.task_create, name="task_create"),
    path("tasks/<int:pk>/done/", views.task_done, name="task_done"),
    path("reassessment-today/", views.reassessment_today, name="reassessment_today"),
]
