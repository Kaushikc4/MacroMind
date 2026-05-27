from django.urls import path

from . import views

app_name = 'foods'

urlpatterns = [
    path('search/', views.search, name='search'),
    path('llm-lookup/', views.llm_lookup, name='llm_lookup'),
    path('llm-save/', views.llm_save, name='llm_save'),
]
