# from django.urls import path

# from .views import (
#     PublicPlanListView,
#     SuperAdminPlanListView,
#     SuperAdminPlanCreateView,
#     SuperAdminPlanRetrieveView,
#     SuperAdminPlanUpdateView,
#     SuperAdminPlanPartialUpdateView,
#     SuperAdminPlanDeactivateView,
#     MySubscriptionView,
#     MySubscriptionInvoiceListView,
#     AssignSubscriptionView,
#     PurchaseSubscriptionView,
#     CreateCheckoutSessionView, 
#     StripeWebhookView
    
# )

# urlpatterns = [
#     path("plans/", PublicPlanListView.as_view(), name="public-plan-list"),

#     path("admin/plans/list/", SuperAdminPlanListView.as_view(), name="super-admin-plan-list"),
#     path("admin/plans/create/", SuperAdminPlanCreateView.as_view(), name="super-admin-plan-create"),
#     path("admin/plans/<uuid:pk>/", SuperAdminPlanRetrieveView.as_view(), name="super-admin-plan-retrieve"),
#     path("admin/plans/<uuid:pk>/update/", SuperAdminPlanUpdateView.as_view(), name="super-admin-plan-update"),
#     path("admin/plans/<uuid:pk>/partial-update/", SuperAdminPlanPartialUpdateView.as_view(), name="super-admin-plan-partial-update"),
#     path("admin/plans/<uuid:pk>/deactivate/", SuperAdminPlanDeactivateView.as_view(), name="super-admin-plan-deactivate"),

#     path("my-subscription/", MySubscriptionView.as_view(), name="my-subscription"),
#     path("me/invoices/", MySubscriptionInvoiceListView.as_view(), name="my-subscription-invoices"),

#     path("assign/", AssignSubscriptionView.as_view(), name="assign-subscription"),
#     path("plan/purchase/", PurchaseSubscriptionView.as_view(), name="purchase-subscription"),

#     path("subscriptions/checkout/", CreateCheckoutSessionView.as_view(), name="subscription-checkout"),
#     path("stripe/webhook/", StripeWebhookView.as_view(), name="stripe-webhook"),

# ]


from django.urls import path

from .views import (
    PlanListCreateAPIView,
    SubscriptionRetrieveAPIView,
    SubscribeAPIView,
    CancelSubscriptionAPIView,
    stripe_webhook,
    StripeSuccessAPIView,
    StripeCancelAPIView,
    PlanRetrieveUpdateAPIView,
    PlanStatusUpdateAPIView,
    PlanRetrieveUpdateAPIView,
    PlanStatusUpdateAPIView,
    CancelSubscriptionAPIView,
    PlanDeleteAPIView,
)

urlpatterns = [

    # PLAN APIs

    # GET → list plans (public)
    # POST → create plan (admin only)
    path("subscription/plan/", PlanListCreateAPIView.as_view(), name="plan-list-create"),

    # SUBSCRIPTION APIs

    # GET → current user subscription (auto-assign free if none)
    path("subscription/me/", SubscriptionRetrieveAPIView.as_view(), name="subscription-me"),

    # POST → subscribe / upgrade / downgrade
    path("subscription/subscribe/", SubscribeAPIView.as_view(), name="subscription-subscribe"),
    # path("subscription/stripe/webhook/", stripe_webhook(), name="stripe-webhook"),
    path("subscription/stripe/webhook/", stripe_webhook, name="stripe-webhook"),

    # POST → cancel subscription
    path("subscription/cancel/", CancelSubscriptionAPIView.as_view(), name="subscription-cancel"),
    path("success/", StripeSuccessAPIView.as_view(), name="stripe-success"),
    path("cancel/", StripeCancelAPIView.as_view(), name="stripe-cancel"),
    path("plans/<uuid:id>/", PlanRetrieveUpdateAPIView.as_view(), name="plan-detail-update"),
    path("plans/<uuid:id>/status/", PlanStatusUpdateAPIView.as_view(), name="plan-status-update"),

    path("plans/<uuid:id>/", PlanRetrieveUpdateAPIView.as_view(), name="plan-detail-update"),
    path("plans/<uuid:id>/status/", PlanStatusUpdateAPIView.as_view(), name="plan-status-update"),

    path("subscription/cancel/", CancelSubscriptionAPIView.as_view(), name="subscription-cancel"),
    # urls.py

    path(
        "plans/<uuid:id>/delete/",
        PlanDeleteAPIView.as_view(),
        name="plan-delete",
    ),


]