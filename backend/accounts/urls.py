from django.urls import path

from . import views

urlpatterns = [
    path('auth/login/', views.LoginView.as_view(), name='auth-login'),
    path('auth/me/', views.MeView.as_view(), name='auth-me'),
    path('auth/logout/', views.LogoutView.as_view(), name='auth-logout'),
]