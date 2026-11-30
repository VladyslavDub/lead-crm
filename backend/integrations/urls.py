from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("webhooks/events", views.WebhookEventViewSet, basename="webhook-event")

urlpatterns = [
    path("webhooks/leads/", views.LeadWebhookView.as_view()),
    path("webhooks/leads/<slug:provider>/", views.LeadWebhookView.as_view()),
    path("webhooks/sample/", views.SampleWebhookView.as_view()),
    *router.urls,
]
