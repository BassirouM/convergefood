from django.urls import path

from kobo import mock_api, views

app_name = "kobo"

urlpatterns = [
    path("synchronisation/", views.sync_page, name="sync"),
    path("synchronisation/tester/", views.check_connection, name="check"),
    path("synchronisation/formulaires/", views.update_forms, name="update_forms"),
    path("kobo/simulation/", views.simulation, name="simulation"),
    path("kobo/simulation/envoyee/<int:kobo_id>/", views.simulation_done, name="simulation_done"),
    path("kobo/validation/", views.validation_list, name="validation"),
    path("kobo/validation/<int:kobo_id>/", views.validate_followup, name="validate"),
    # API Kobo simulée : mêmes adresses et même format que l'API de Kobo (démonstration seulement)
    path("kobo-mock/api/v2/assets/<str:uid>/data/", mock_api.mock_data, name="mock_data"),
    path("kobo-mock/api/v2/assets/<str:uid>/data/<int:kobo_id>/", mock_api.mock_submission, name="mock_submission"),
    path("kobo-mock/api/v2/assets/<str:uid>/data/<int:kobo_id>/validation_status/",
         mock_api.mock_validation_status, name="mock_validation"),
    path("kobo-mock/submission", mock_api.openrosa_submission, name="mock_openrosa_submission"),
    path("kobo-mock/api/v1/submissions", mock_api.ona_submissions, name="mock_ona_submissions"),
    path("kobo-mock/api/v2/assets/<str:uid>/", mock_api.asset, name="mock_asset"),
    path("kobo-mock/media/<str:folder>/<str:name>", mock_api.media, name="mock_media"),
    # Les mêmes données dans le dialecte Ona (API v1), la technologie de MoDa
    path("kobo-mock/api/v1/forms/<int:form_id>", mock_api.ona_form, name="mock_ona_form"),
    path("kobo-mock/api/v1/forms/<int:form_id>/form.json", mock_api.ona_form_json, name="mock_ona_form_json"),
    path("kobo-mock/api/v1/data/<int:form_id>", mock_api.ona_data, name="mock_ona_data"),
    path("kobo-mock/api/v1/data/<int:form_id>/<int:kobo_id>", mock_api.ona_submission, name="mock_ona_submission"),
    path("kobo-mock/api/v1/submissionreview", mock_api.ona_review, name="mock_ona_review"),
    # Réception en direct : Kobo (service REST) envoie chaque soumission ici
    path("api/kobo/<str:form_key>/", views.webhook, name="webhook"),
]
