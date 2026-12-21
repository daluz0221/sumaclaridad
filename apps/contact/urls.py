from django.urls import path

from .views import ContactoEnviadoView, ContactoView

# Se incluye en /contacto/ (core/urls.py). Sin namespace: 'contacto', 'contacto_enviado'.
urlpatterns = [
    path('', ContactoView.as_view(), name='contacto'),
    path('enviado/', ContactoEnviadoView.as_view(), name='contacto_enviado'),
]
