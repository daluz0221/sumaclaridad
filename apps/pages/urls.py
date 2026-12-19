from django.urls import path

from .views import CambiarAmbitoView, LegalIndexView, LegalView

# Se incluye en /legal/ (core/urls.py). Sin namespace: 'legal_ambito'.
urlpatterns = [
    path('', LegalIndexView.as_view(), name='legal_index'),
    path('ambito/', CambiarAmbitoView.as_view(), name='legal_ambito'),
    path('<slug:documento>/<slug:ambito>/', LegalView.as_view(), name='legal'),
]
