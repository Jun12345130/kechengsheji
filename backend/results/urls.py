from django.urls import path

from .views import (
    JuniorSchoolResultView,
    PlanResultDetailView,
    PlanResultListView,
    RunDiffView,
    RunExportView,
    RunStatsView,
    StudentResultDetailView,
    StudentResultListView,
)

urlpatterns = [
    path(
        'runs/<int:run_id>/results/students/',
        StudentResultListView.as_view(),
        name='result-students',
    ),
    path(
        'runs/<int:run_id>/results/students/<int:student_id>/',
        StudentResultDetailView.as_view(),
        name='result-student-detail',
    ),
    path(
        'runs/<int:run_id>/results/plans/',
        PlanResultListView.as_view(),
        name='result-plans',
    ),
    path(
        'runs/<int:run_id>/results/plans/<int:plan_id>/',
        PlanResultDetailView.as_view(),
        name='result-plan-detail',
    ),
    path(
        'runs/<int:run_id>/results/junior-schools/<int:junior_school_id>/',
        JuniorSchoolResultView.as_view(),
        name='result-junior-school',
    ),
    path('runs/<int:run_id>/stats/', RunStatsView.as_view(), name='run-stats'),
    path('runs/<int:run_id>/export/', RunExportView.as_view(), name='run-export'),
    path(
        'runs/<int:run_id>/diff/<int:other_run_id>/',
        RunDiffView.as_view(),
        name='run-diff',
    ),
]