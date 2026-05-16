from subscriptions.models import Subscription
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from django.db.models import Q





def get_active_subscription(user):
    return (
        Subscription.objects
        .select_related("plan")
        .filter(
            user=user,
            status=Subscription.STATUS_ACTIVE,
        )
        .filter(
            Q(expires_at__isnull=True) |
            Q(expires_at__gte=timezone.now())
        )
        .first()
    )
    
def check_limit(user, field_name, model, filter_kwargs=None):
    subscription = get_active_subscription(user)

    if not subscription or not subscription.plan:
        raise ValidationError("No active subscription found.")

    limit = getattr(subscription.plan, field_name, None)

    if limit is None:
        return True  # unlimited

    qs = model.objects.all()

    if filter_kwargs:
        qs = qs.filter(**filter_kwargs)

    count = qs.count()

    if count >= limit:
        raise ValidationError(
            f"{field_name} limit reached ({limit}). Upgrade your plan."
        )

    return True