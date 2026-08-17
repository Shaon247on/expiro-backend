from django.contrib import admin

from .models import Plan, Subscription, SubscriptionInvoice


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "plan_type",
        "price_monthly",
        "price_yearly",
        "currency",
        "is_recommended",
        "is_active",
        "sort_order",
    )
    list_editable = (
        "price_monthly",
        "price_yearly",
        "is_recommended",
        "is_active",
        "sort_order",
    )
    list_filter = ("plan_type", "is_active", "is_recommended")
    search_fields = ("name", "plan_type")
    ordering = ("sort_order", "price_monthly")


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "plan",
        "billing_cycle",
        "status",
        "started_at",
        "expires_at",
        "auto_renew",
    )
    list_filter = ("status", "billing_cycle", "auto_renew")
    search_fields = ("user__email",)
    raw_id_fields = ("user", "plan")


@admin.register(SubscriptionInvoice)
class SubscriptionInvoiceAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "plan",
        "amount",
        "currency",
        "billing_cycle",
        "payment_method",
        "transaction_id",
        "created_at",
    )
    list_filter = ("billing_cycle", "payment_method")
    search_fields = ("user__email", "transaction_id")
    raw_id_fields = ("user", "subscription", "plan")
