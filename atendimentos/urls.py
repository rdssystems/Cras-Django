from django.urls import path

from . import views

app_name = 'atendimentos'

urlpatterns = [
    path('', views.lista, name='lista'),
    path('<int:pk>/excluir/', views.excluir, name='excluir'),
    path('motivos/', views.motivos, name='motivos'),
    path('motivos/<int:pk>/remover/', views.motivo_remover, name='motivo_remover'),
]
