"""基础数据域路由（路径与前端 api/index.js 对齐）。"""

from django.urls import path

from . import views

urlpatterns = [
    path('meta/enums/', views.MetaEnumsView.as_view(), name='meta-enums'),
    path('meta/options/', views.MetaOptionsView.as_view(), name='meta-options'),
    path('data-versions/', views.DataVersionListView.as_view(), name='data-version-list'),
    path('data-versions/<int:pk>/', views.DataVersionDetailView.as_view(), name='data-version-detail'),
    path('data-versions/<int:pk>/clone/', views.DataVersionCloneView.as_view(), name='data-version-clone'),
    path('data-versions/<int:pk>/lock/', views.DataVersionLockView.as_view(), name='data-version-lock'),
    path('data-versions/<int:pk>/freeze/', views.DataVersionFreezeView.as_view(), name='data-version-freeze'),
    path(
        'data-versions/<int:pk>/unfreeze-requests/',
        views.UnfreezeRequestCreateView.as_view(),
        name='unfreeze-request-create',
    ),
    path('unfreeze-requests/', views.UnfreezeRequestListView.as_view(), name='unfreeze-request-list'),
    path(
        'unfreeze-requests/<int:pk>/review/',
        views.UnfreezeRequestReviewView.as_view(),
        name='unfreeze-request-review',
    ),
    path('high-schools/', views.HighSchoolListView.as_view(), name='high-school-list'),
    path('high-schools/<int:pk>/', views.HighSchoolDetailView.as_view(), name='high-school-detail'),
    path('junior-schools/', views.JuniorSchoolListView.as_view(), name='junior-school-list'),
    path('junior-schools/<int:pk>/', views.JuniorSchoolDetailView.as_view(), name='junior-school-detail'),
    path('students/', views.StudentListView.as_view(), name='student-list'),
    path('students/<int:pk>/', views.StudentDetailView.as_view(), name='student-detail'),
    path('students/<int:pk>/history/', views.StudentHistoryView.as_view(), name='student-history'),
    path('plans/', views.PlanListView.as_view(), name='plan-list'),
    path('plans/<int:pk>/', views.PlanDetailView.as_view(), name='plan-detail'),
    path('qualifications/', views.QualificationListView.as_view(), name='qualification-list'),
    path('qualifications/<int:pk>/', views.QualificationDetailView.as_view(), name='qualification-detail'),
    path('choices/', views.ChoiceListView.as_view(), name='choice-list'),
    path('choices/bulk/', views.ChoiceBulkView.as_view(), name='choice-bulk'),
    path('choices/<int:pk>/', views.ChoiceDetailView.as_view(), name='choice-detail'),
]
