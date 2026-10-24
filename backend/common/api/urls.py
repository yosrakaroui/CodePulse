from django.urls import path

from common.api.views import HealthLiveView, HealthReadyView

urlpatterns = [
    path("live/", HealthLiveView.as_view(), name="health-live"),
    path("ready/", HealthReadyView.as_view(), name="health-ready"),
]
