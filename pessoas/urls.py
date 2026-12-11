from django.urls import path

from . import views

app_name = 'pessoas'

urlpatterns = [
    path('', views.lista, name='lista'),
    path('buscar/', views.buscar, name='buscar'),
    path('<int:pk>/', views.detalhe, name='detalhe'),
]
