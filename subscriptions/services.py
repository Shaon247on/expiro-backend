from django.db import transaction
from django.utils import timezone

from .models import Plan, Subscription, SubscriptionInvoice


@transaction.atomic
def activate_free_subscription(user, plan):
    if plan.plan_type != Plan.PLAN_FREE:
        raise ValueError("Only free plan can be activated directly.")

    subscription, _ = Subscription.objects.update_or_create(
        user=user,
        defaults={
            "plan": plan,
            "billing_cycle": Subscription.BILLING_MONTHLY,
            "status": Subscription.STATUS_ACTIVE,
            "started_at": timezone.now(),
            "expires_at": None,
            "auto_renew": False,
            "stripe_customer_id": None,
            "stripe_subscription_id": None,
        }
    )

    return subscription


@transaction.atomic
def activate_paid_subscription_after_payment(
    user,
    plan,
    billing_cycle,
    amount,
    transaction_id,
    stripe_customer_id=None,
    stripe_subscription_id=None,
    raw_payload=None,
):
    subscription, _ = Subscription.objects.update_or_create(
        user=user,
        defaults={
            "plan": plan,
            "billing_cycle": billing_cycle,
            "status": Subscription.STATUS_ACTIVE,
            "started_at": timezone.now(),
            "expires_at": None,
            "auto_renew": True,
            "stripe_customer_id": stripe_customer_id,
            "stripe_subscription_id": stripe_subscription_id,
            "metadata": {
                "stripe_customer_id": stripe_customer_id,
                "stripe_subscription_id": stripe_subscription_id,
            },
        }
    )

    SubscriptionInvoice.objects.get_or_create(
        transaction_id=transaction_id,
        defaults={
            "user": user,
            "subscription": subscription,
            "plan": plan,
            "amount": amount,
            "currency": plan.currency,
            "billing_cycle": billing_cycle,
            "payment_method": "stripe",
            "raw_payload": raw_payload or {},
        }
    )

    return subscription

    