"""阶段四路由。"""

from django.urls import path

from .views import (
    DataGenerationCreateView,
    DataGenerationDetailView,
    RuleConfigCurrentView,
    RuleConfigPreviewView,
)

urlpatterns = [
    path('data-generations/', DataGenerationCreateView.as_view(), name='data-generation-create'),
    path('data-generations/<int:pk>/', DataGenerationDetailView.as_view(), name='data-generation-detail'),
    path('rule-configs/current/', RuleConfigCurrentView.as_view(), name='rule-config-current'),
    path('rule-configs/preview-tiers/', RuleConfigPreviewView.as_view(), name='rule-config-preview'),
]