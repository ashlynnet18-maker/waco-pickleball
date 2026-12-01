from django.contrib import admin
from django.urls import path

from leagues import views

urlpatterns = [
    path('', views.home, name='home'),
    path('admin/', admin.site.urls),
    path('organizer/', views.organizer, name='organizer'),
    path('division/<int:pk>/', views.division_page, name='division'),
    path('division/<int:pk>/schedule/', views.schedule, name='schedule'),
    path('game/<int:pk>/score/', views.score, name='score'),
]
