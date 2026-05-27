from django.urls import path

from . import views

app_name = 'journal'

urlpatterns = [
    path('login/', views.login, name='login'),
    path('logout/', views.logout, name='logout'),
    path('', views.dashboard, name='dashboard'),
    path('day/<str:date_str>/', views.dashboard, name='dashboard_for_date'),
    path('log/', views.log_meal, name='log_meal'),
    path('entry/<int:pk>/delete/', views.delete_entry, name='delete_entry'),
    path('targets/', views.targets, name='targets'),
    path('plans/', views.plans_list, name='plans_list'),
    path('plans/new/', views.plan_create, name='plan_create'),
    path('plans/<int:pk>/', views.plan_detail, name='plan_detail'),
    path('plans/<int:pk>/apply/', views.plan_apply, name='plan_apply'),
    path('plans/<int:pk>/add-entry/', views.plan_add_entry, name='plan_add_entry'),
    path('templates/', views.templates_list, name='templates_list'),
    path('templates/<int:pk>/apply/', views.template_apply, name='template_apply'),
]
