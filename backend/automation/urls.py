from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("rules", views.AutomationRuleViewSet, basename="rule")
router.register("tasks", views.TaskLogViewSet, basename="task")

urlpatterns = router.urls
