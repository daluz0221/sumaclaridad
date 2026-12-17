from django.urls import path

from .views import OpinionView

app_name = 'reviews'

urlpatterns = [
    path('opinion/', OpinionView.as_view(), name='opinion'),
]
