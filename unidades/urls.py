from django.urls import path

from . import views

app_name = 'unidades'

urlpatterns = [
    path('', views.lista, name='lista'),
    path('nova/', views.criar, name='criar'),
    path('trocar/', views.trocar, name='trocar'),
    path('<int:pk>/editar/', views.editar, name='editar'),
]
