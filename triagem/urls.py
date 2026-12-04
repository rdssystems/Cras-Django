from django.urls import path

from . import views

app_name = 'triagem'

urlpatterns = [
    path('registrar/', views.registrar, name='registrar'),
    path('filas/', views.filas, name='filas'),
    path('filas/atualizar/', views.filas_atualizar, name='filas_atualizar'),
    path('atender/<int:pk>/', views.atender, name='atender'),
    path('atendimento/<int:pk>/', views.atendimento, name='atendimento'),
    path('atendimento/<int:pk>/cpf/', views.informar_cpf, name='informar_cpf'),
    path('atendimento/<int:pk>/concluir/', views.concluir, name='concluir'),
    path('atendimento/<int:pk>/devolver/', views.devolver, name='devolver'),
    path('controle/', views.controle, name='controle'),
    path('controle/atualizar/', views.controle_atualizar, name='controle_atualizar'),
]
