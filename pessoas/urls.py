from django.urls import path

from . import views

app_name = 'pessoas'

urlpatterns = [
    path('buscar/', views.buscar, name='buscar'),
]
