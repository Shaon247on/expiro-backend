# from django.urls import path

# from .views import SubscriptionReportView,RecentSubscriptionListView,DashboardAnalyticsView,ProductMonthlyStatusLineChartView,AdminListView,DashboardAnalyticsView,RecentActivityView,RecentActivityAdminView,AdminStatusUpdateView,SubscriptionAnalyticsView

# urlpatterns = [
#     path("dashboard/analytics/", DashboardAnalyticsView.as_view(), name="dashboard-analytics"),
#     path(
#         "monthly-product-count-line-chart/",
#         ProductMonthlyStatusLineChartView.as_view(),
#         name="monthly-product-count-line-chart",
#     ),
#     path("dashboard/admins/", AdminListView.as_view(), name="admin-list"),
#     path("dashboard/analytics/", DashboardAnalyticsView.as_view(), name="dashboard-analytics"),

#     path("dashboard/recent-activities/", RecentActivityView.as_view(), name="recent-activities"),
#     path("dashboard/admin/recent-activities/", RecentActivityAdminView.as_view()),
#     path("dashboard/admins/<uuid:admin_id>/status/", AdminStatusUpdateView.as_view()),
#     path("dashboard/subscriptions/analytics/", SubscriptionAnalyticsView.as_view(), name="subscription-analytics"),

#     path("dashboard/subscriptions/report/", SubscriptionReportView.as_view(), name="subscription-report"),

#     path(
#         "dashboard/subscriptions/recent/",
#         RecentSubscriptionListView.as_view(),
#         name="recent-subscription-list",
#     ),


# ]
from django.urls import path

from .views import (
    DashboardAnalyticsView,
    ProductMonthlyStatusLineChartView,
    AdminListView,
    RecentActivityView,
    RecentActivityAdminView,
    AdminStatusUpdateView,
    SubscriptionAnalyticsView,
    SubscriptionReportView,
    RecentSubscriptionListView,
)

urlpatterns = [
    path("dashboard/analytics/", DashboardAnalyticsView.as_view(), name="dashboard-analytics"),

    path(
        "monthly-product-count-line-chart/",
        ProductMonthlyStatusLineChartView.as_view(),
        name="monthly-product-count-line-chart",
    ),

    path("dashboard/admins/", AdminListView.as_view(), name="admin-list"),

    path("dashboard/recent-activities/", RecentActivityView.as_view(), name="recent-activities"),

    # path(
    #     "dashboard/admin/recent-activities/",
    #     RecentActivityAdminView.as_view(),
    #     name="admin-recent-activities",
    # ),

    path(
        "dashboard/admins/<uuid:admin_id>/status/",
        AdminStatusUpdateView.as_view(),
        name="admin-status-update",
    ),

    path(
        "dashboard/subscriptions/analytics/",
        SubscriptionAnalyticsView.as_view(),
        name="subscription-analytics",
    ),

    path(
        "dashboard/subscriptions/report/",
        SubscriptionReportView.as_view(),
        name="subscription-report",
    ),

    path(
        "dashboard/subscriptions/recent/",
        RecentSubscriptionListView.as_view(),
        name="recent-subscription-list",
    ),
]