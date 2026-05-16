from django.db import models

# Create your models here.
import uuid
from decimal import Decimal
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.db import models

import uuid



import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class Plan(models.Model):
    PLAN_FREE = "free"
    PLAN_STARTER = "starter"
    PLAN_PROFESSIONAL = "professional"
    PLAN_ENTERPRISE = "enterprise"

    PLAN_TYPE_CHOICES = [
        (PLAN_FREE, "Free"),
        (PLAN_STARTER, "Starter"),
        (PLAN_PROFESSIONAL, "Professional"),
        (PLAN_ENTERPRISE, "Enterprise"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    name = models.CharField(max_length=100)

    # TEMPORARY nullable because existing rows need plan_type.
    # After data is filled, change to: unique=True, null=False, blank=False
    plan_type = models.CharField(
        max_length=30,
        choices=PLAN_TYPE_CHOICES,
        null=True,
        blank=True,
    )

    currency = models.CharField(max_length=10, default="eur")
    price_monthly = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    price_yearly = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    products_limit = models.PositiveIntegerField(null=True, blank=True)
    users_limit = models.PositiveIntegerField(null=True, blank=True)
    locations_limit = models.PositiveIntegerField(null=True, blank=True)
    monthly_sales_limit = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    alerts_per_week = models.PositiveIntegerField(null=True, blank=True)
    traceability = models.BooleanField(default=False)

    support = models.CharField(max_length=255, blank=True)
    features = models.JSONField(default=list)

    is_recommended = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    stripe_monthly_price_id = models.CharField(max_length=255, null=True, blank=True)
    stripe_yearly_price_id = models.CharField(max_length=255, null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "subscription_plans"  # IMPORTANT: match existing DB table
        ordering = ["sort_order", "price_monthly"]

    def __str__(self):
        return self.name


class Subscription(models.Model):
    BILLING_MONTHLY = "monthly"
    BILLING_YEARLY = "yearly"

    BILLING_CHOICES = [
        (BILLING_MONTHLY, "Monthly"),
        (BILLING_YEARLY, "Yearly"),
    ]

    STATUS_ACTIVE = "active"
    STATUS_CANCELLED = "cancelled"
    STATUS_PAST_DUE = "past_due"
    STATUS_INCOMPLETE = "incomplete"

    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_CANCELLED, "Cancelled"),
        (STATUS_PAST_DUE, "Past Due"),
        (STATUS_INCOMPLETE, "Incomplete"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="subscription",
    )
    plan = models.ForeignKey(
        Plan,
        on_delete=models.PROTECT,
        related_name="subscriptions",
    )

    billing_cycle = models.CharField(
        max_length=20,
        choices=BILLING_CHOICES,  
        default=BILLING_MONTHLY,
        null=True,
        blank=True,
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE)

    started_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, blank=True)

    auto_renew = models.BooleanField(default=True)

    stripe_customer_id = models.CharField(max_length=255, null=True, blank=True)
    stripe_subscription_id = models.CharField(max_length=255, null=True, blank=True)

    metadata = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "subscriptions"  # IMPORTANT: match existing DB table

    def is_active_subscription(self):
        if self.status != self.STATUS_ACTIVE:
            return False

        if self.expires_at and self.expires_at < timezone.now():
            return False

        return True

    def __str__(self):
        return f"{self.user} - {self.plan.name}"
        


class SubscriptionInvoice(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="subscription_invoices",
    )
    subscription = models.ForeignKey(
        Subscription,
        on_delete=models.CASCADE,
        related_name="invoices",
    )
    plan = models.ForeignKey(
        Plan,
        on_delete=models.PROTECT,
        related_name="invoices",
    )

    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=10, default="eur")
    billing_cycle = models.CharField(max_length=20, choices=Subscription.BILLING_CHOICES)

    payment_method = models.CharField(max_length=50, default="stripe")
    transaction_id = models.CharField(max_length=255, unique=True)

    raw_payload = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "subscription_invoices"  # IMPORTANT: match existing DB table
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} - {self.amount} {self.currency}"