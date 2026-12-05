from django.urls import path
from . import views

urlpatterns = [
    # Organizer Hub Dashboard & Events
    path('', views.organizer_dashboard, name='organizer_dashboard'),
    path('dashboard/', views.organizer_dashboard, name='organizer_dashboard_alias'),
    path('dashboard/events/new/', views.event_setup_view, name='event_create'),
    path('dashboard/events/<int:event_id>/edit/', views.event_setup_view, name='event_edit'),
    path('dashboard/events/sample-csv/', views.download_sample_csv, name='download_sample_csv'),

    # CSV Upload, Validation Preview & Bulk Generation
    path('dashboard/csv-upload/', views.csv_upload_view, name='csv_upload'),
    path('dashboard/csv-preview/', views.csv_preview_view, name='csv_preview'),
    path('dashboard/import-batch/<int:batch_id>/review/', views.ai_review_view, name='ai_review'),
    path('dashboard/import-batch/<int:batch_id>/save-decision/', views.save_batch_decision_view, name='save_batch_decision'),
    path('dashboard/import-batch/<int:batch_id>/confirm/', views.csv_generate_confirm_view, name='csv_generate_confirm_batch'),
    path('dashboard/import-batch/<int:batch_id>/delete/', views.delete_import_batch_view, name='delete_import_batch'),
    path('dashboard/import-batch/<int:batch_id>/download-errors/', views.download_errors_csv_view, name='download_errors_csv_batch'),

    # Backwards compatibility routes
    path('dashboard/ai-review/<int:run_id>/', views.ai_review_view, name='ai_review_run'),
    path('dashboard/agent-runs/<int:run_id>/', views.agent_run_detail_view, name='agent_run_detail'),
    path('dashboard/csv-preview/download-errors/', views.download_errors_csv_view, name='download_errors_csv'),
    path('dashboard/csv-preview/confirm/', views.csv_generate_confirm_view, name='csv_generate_confirm'),

    # Certificates Management
    path('dashboard/certificates/', views.certificates_list_view, name='certificates_list'),
    path('dashboard/certificates/export-links/', views.export_all_links_csv_view, name='export_links_csv'),
    path('dashboard/certificates/<int:cert_id>/toggle-revocation/', views.certificate_toggle_revocation_view, name='certificate_toggle_revocation'),
    path('dashboard/certificates/<int:cert_id>/delete/', views.certificate_delete_view, name='certificate_delete'),

    # Public certificate & preview views (No login required)
    path('c/<str:verification_id>/', views.public_certificate_view, name='public_certificate'),
    path('c/<str:verification_id>/preview.png', views.certificate_preview_png, name='certificate_preview_png'),
    path('c/<str:verification_id>/download/png/', views.download_certificate_png_view, name='download_certificate_png'),
    path('c/<str:verification_id>/download/pdf/', views.download_certificate_pdf_view, name='download_certificate_pdf'),
    path('c/<str:verification_id>/download/mp4/', views.download_certificate_mp4_view, name='download_certificate_mp4'),

    # Organizer bulk ZIP export
    path('dashboard/events/<int:event_id>/download-zip/', views.download_event_zip_view, name='download_event_zip'),
    
    # Public verification views (No login required)
    path('verify/', views.public_verify_view, name='public_verify_lookup'),
    path('verify/<str:verification_id>/', views.public_verify_view, name='public_verify'),

    # Event deletion (cascades to certificates)
    path('dashboard/events/<int:event_id>/delete/', views.event_delete_view, name='event_delete'),

    # Public health check endpoint
    path('healthz/', views.healthz_view, name='healthz'),
    path('healthz', views.healthz_view),

    # Debug-only Design Lab
    path('design-lab/', views.design_lab_view, name='design_lab'),
]
