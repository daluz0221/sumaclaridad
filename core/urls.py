"""
URL configuration for core project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include

from apps.notifications.views import lista_correos, ver_correo
from apps.pages.views import HomeView, PreguntasFrecuentesView
from core.media import serve_public_media

urlpatterns = [
    path('', HomeView.as_view(), name='root'),
    path('preguntas-frecuentes/', PreguntasFrecuentesView.as_view(), name='preguntas_frecuentes'),
    # SPEC 13: vista previa de los correos. Va antes de admin.site.urls, que captura /admin/*.
    path('admin/correos/', lista_correos, name='correos_lista'),
    path('admin/correos/<slug:nombre>/', ver_correo, name='correos_ver'),
    path('admin/', admin.site.urls),
    path('accounts/', include('apps.accounts.urls')),
    path('accounts/', include('apps.reviews.urls')),
    path('curso/', include('apps.enrollment.urls')),
    path('legal/', include('apps.pages.urls')),
    path('contacto/', include('apps.contact.urls')),
    path('media/public/<path:path>', serve_public_media, name='public_media'),
]
