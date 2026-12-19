from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("about/", views.about, name="about"),
    path("patients/", views.patient_list, name="patient_list"),
    path("patients/add/", views.patient_add, name="patient_add"),
    path("patients/<int:pk>/edit/", views.patient_edit, name="patient_edit"),
    path("patients/<int:pk>/deactivate/", views.patient_delete, name="patient_delete"),
    path("appointments/", views.appointment_list, name="appointment_list"),
    path("appointments/add/", views.appointment_add, name="appointment_add"),
    path("appointments/<int:pk>/edit/", views.appointment_edit, name="appointment_edit"),
    path("clinic/queue/", views.clinic_queue, name="clinic_queue"),
    path("clinic/check-in/", views.clinic_check_in, name="clinic_check_in"),
    path("clinic/queue/<int:pk>/action/<slug:action>/", views.clinic_queue_action, name="clinic_queue_action"),
    path("patients/<int:patient_pk>/encounters/", views.patient_encounters, name="patient_encounters"),
    path("encounters/<int:pk>/", views.encounter_edit, name="encounter_edit"),
    path("admissions/", views.admission_list, name="admission_list"),
    path("admissions/add/", views.admission_add, name="admission_add"),
    path("admissions/<int:pk>/", views.admission_detail, name="admission_detail"),
    path("admissions/<int:pk>/discharge/", views.admission_discharge, name="admission_discharge"),
    path("admissions/<int:pk>/transfer/", views.admission_transfer, name="admission_transfer"),
    path("inventory/", views.inventory_list, name="inventory_list"),
    path("inventory/items/add/", views.supply_item_add, name="supply_item_add"),
    path("inventory/lots/add/", views.supply_lot_add, name="supply_lot_add"),
    path("inventory/movements/add/", views.stock_movement_add, name="stock_movement_add"),
]
