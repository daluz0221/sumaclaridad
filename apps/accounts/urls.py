from django.urls import path

from apps.documents.views import MiCertificadoDownloadView

from .views import (
    AccessDeniedView,
    ConsentimientoView,
    ProfileView,
    RegisterView,
    UserLoginView,
    UserLogoutView,
    UserPasswordResetCompleteView,
    UserPasswordResetConfirmView,
    UserPasswordResetDoneView,
    UserPasswordResetView,
)

app_name = 'accounts'

urlpatterns = [
    path('register/', RegisterView.as_view(), name='register'),
    path('login/', UserLoginView.as_view(), name='login'),
    path('logout/', UserLogoutView.as_view(), name='logout'),
    path('profile/', ProfileView.as_view(), name='profile'),
    path('certificados/<str:codigo>/', MiCertificadoDownloadView.as_view(), name='certificate_download'),
    path('password-reset/', UserPasswordResetView.as_view(), name='password_reset'),
    path('password-reset/done/', UserPasswordResetDoneView.as_view(), name='password_reset_done'),
    path('password-reset/confirm/<uidb64>/<token>/', UserPasswordResetConfirmView.as_view(), name='password_reset_confirm'),
    path('password-reset/complete/', UserPasswordResetCompleteView.as_view(), name='password_reset_complete'),
    path('consentimiento/', ConsentimientoView.as_view(), name='consentimiento'),
    path('access-denied/', AccessDeniedView.as_view(), name='access_denied'),
]