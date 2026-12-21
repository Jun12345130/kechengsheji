"""阶段四路由。"""

from django.urls import path

from .views import (
    DataGenerationCreateView,
    DataGenerationDetailView,
    RuleChangeLogListView,
    RuleConfigCurrentView,
    RuleConfigPreviewView,
    RuleConfigReviewView,
)

urlpatterns = [
    path('data-generations/', DataGenerationCreateView.as_view(), name='data-generation-create'),
    path('data-generations/<int:pk>/', DataGenerationDetailView.as_view(), name='data-generation-detail'),
    path('rule-configs/current/', RuleConfigCurrentView.as_view(), name='rule-config-current'),
    path('rule-configs/preview-tiers/', RuleConfigPreviewView.as_view(), name='rule-config-preview'),
    path('rule-configs/review/', RuleConfigReviewView.as_view(), name='rule-config-review'),
    path('rule-configs/logs/', RuleChangeLogListView.as_view(), name='rule-config-logs'),
]
