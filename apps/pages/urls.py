from django.urls import path

from .views import CambiarAmbitoView

# Se incluye en /legal/ (core/urls.py). Sin namespace: 'legal_ambito'.
urlpatterns = [
    path('ambito/', CambiarAmbitoView.as_view(), name='legal_ambito'),
]
