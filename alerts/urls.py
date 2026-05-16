from django.urls import path
from alerts.views import (
    DashboardAlertSummaryView,
    ProductNotificationListView,
    MarkNotificationReadView,
    ProductNotificationDetailView
)

urlpatterns = [
    path("summary/", DashboardAlertSummaryView.as_view(), name="alert-summary"),
    path("notifications/", ProductNotificationListView.as_view(), name="notification-list"),
    path("notifications/<uuid:pk>/read/", MarkNotificationReadView.as_view(), name="notification-mark-read"),
    path("notifications/<uuid:pk>/", ProductNotificationDetailView.as_view(), name="notification-detail"),
]