from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter(trailing_slash=True)
router.register("leads", views.LeadViewSet, basename="lead")
router.register("stages", views.PipelineStageViewSet, basename="stage")
router.register("sources", views.LeadSourceViewSet, basename="source")
router.register("imports", views.LeadImportViewSet, basename="import")

urlpatterns = [
    path("pipeline/", views.PipelineView.as_view()),
    path("dashboard/", views.DashboardView.as_view()),
    *router.urls,
]
