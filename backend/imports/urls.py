from django.urls import path

from .views import ImportCreateView, ImportDetailView, ImportTemplateView

urlpatterns = [
    path('imports/', ImportCreateView.as_view(), name='import-create'),
    path('imports/templates/<str:entity>/', ImportTemplateView.as_view(), name='import-template'),
    path('imports/<int:pk>/', ImportDetailView.as_view(), name='import-detail'),
]