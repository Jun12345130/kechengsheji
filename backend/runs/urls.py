from django.urls import path

from .views import (
    RunBalancesView,
    RunCancelView,
    RunDeletionLogListView,
    RunDetailView,
    RunEventsView,
    RunExecuteView,
    RunListCreateView,
    RunPrecheckView,
    RunProgressView,
    RunReconciliationView,
    RunTransfersView,
)

urlpatterns = [
    path('runs/', RunListCreateView.as_view(), name='run-list'),
    path('runs/deletion-logs/', RunDeletionLogListView.as_view(), name='run-deletion-logs'),
    path('runs/<int:pk>/', RunDetailView.as_view(), name='run-detail'),
    path('runs/<int:pk>/precheck/', RunPrecheckView.as_view(), name='run-precheck'),
    path('runs/<int:pk>/execute/', RunExecuteView.as_view(), name='run-execute'),
    path('runs/<int:pk>/progress/', RunProgressView.as_view(), name='run-progress'),
    path('runs/<int:pk>/cancel/', RunCancelView.as_view(), name='run-cancel'),
    path('runs/<int:pk>/balances/', RunBalancesView.as_view(), name='run-balances'),
    path('runs/<int:pk>/transfers/', RunTransfersView.as_view(), name='run-transfers'),
    path('runs/<int:pk>/events/', RunEventsView.as_view(), name='run-events'),
    path('runs/<int:pk>/reconciliation/', RunReconciliationView.as_view(), name='run-reconciliation'),
]
