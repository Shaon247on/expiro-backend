# plans/views.py

from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError, NotFound
from common.permissions import IsAdminOnly, IsStaf, IsSuperAdmin

from .models import Plan, Subscription
from .serializers import (
    PlanSerializer,
    PlanCreateUpdateSerializer,
    SubscriptionSerializer,
    SubscribeSerializer,
    MySubscriptionSerializer
)

import stripe
import logging

from django.conf import settings
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
import stripe
from django.conf import settings
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError

from .models import Plan, Subscription
from .serializers import SubscribeSerializer, SubscriptionSerializer
from .models import Subscription
from .serializers import MySubscriptionSerializer
from rest_framework import generics
from rest_framework.permissions import AllowAny

from accounts.models import User
from .models import Plan, Subscription, SubscriptionInvoice

logger = logging.getLogger(__name__)

# =========================
# PLAN APIs
# =========================

class PlanListCreateAPIView(generics.ListCreateAPIView):
    queryset = Plan.objects.all()

    def get_permissions(self):
        # GET → public
        # POST → admin only
        return [IsSuperAdmin()] if self.request.method == "POST" else [AllowAny()]

    def get_serializer_class(self):
        return PlanCreateUpdateSerializer if self.request.method == "POST" else PlanSerializer

    def get_queryset(self):
        return Plan.objects.filter(is_active=True).order_by("sort_order", "price_monthly")

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        serializer = self.get_serializer(queryset, many=True)

        return Response({
            "success": True,
            "message": "Plans fetched successfully.",
            "count": queryset.count(),
            "data": serializer.data,
        }, status=status.HTTP_200_OK)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)

        serializer.is_valid(raise_exception=True)
        plan = serializer.save()

        return Response({
            "success": True,
            "message": "Plan created successfully.",
            "data": PlanSerializer(plan).data,
        }, status=status.HTTP_201_CREATED)



# =========================
# SUBSCRIPTION APIs
# =========================
class SubscriptionRetrieveAPIView(generics.RetrieveAPIView):
    serializer_class = MySubscriptionSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        subscription = Subscription.objects.select_related("plan").filter(
            user=self.request.user
        ).first()

        if not subscription:
            raise NotFound("No subscription found.")

        return subscription



class SubscribeAPIView(generics.GenericAPIView):
    serializer_class = SubscribeSerializer
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        plan = serializer.validated_data["plan"]
        billing_cycle = serializer.validated_data["billing_cycle"]

        # 🔥 SET STRIPE KEY (CRITICAL)
        stripe.api_key = settings.STRIPE_SECRET_KEY

        if not stripe.api_key:
            raise ValidationError("Stripe secret key is not configured.")

        # =========================
        # FREE PLAN
        # =========================
        if plan.plan_type == Plan.PLAN_FREE:
            subscription, _ = Subscription.objects.update_or_create(
                user=request.user,
                defaults={
                    "plan": plan,
                    "billing_cycle": billing_cycle,
                    "status": Subscription.STATUS_ACTIVE,
                    "auto_renew": False,
                }
            )

            return Response({
                "success": True,
                "message": "Free plan activated.",
                "data": SubscriptionSerializer(subscription).data
            })

        # =========================
        # ENTERPRISE BLOCK
        # =========================
        if plan.plan_type == Plan.PLAN_ENTERPRISE:
            return Response({
                "success": False,
                "message": "Enterprise requires contact with sales."
            }, status=status.HTTP_400_BAD_REQUEST)

        # =========================
        # PAID PLAN → STRIPE
        # =========================
        price_id = (
            plan.stripe_yearly_price_id
            if billing_cycle == Subscription.BILLING_YEARLY
            else plan.stripe_monthly_price_id
        )

        if not price_id:
            raise ValidationError("Stripe price not configured for this plan.")

        try:
            checkout_session = stripe.checkout.Session.create(
                payment_method_types=["card"],
                mode="subscription",
                customer_email=request.user.email,
                line_items=[{
                    "price": price_id,
                    "quantity": 1,
                }],
                metadata={
                    "user_id": str(request.user.id),
                    "plan_id": str(plan.id),
                    "billing_cycle": billing_cycle,
                },
                subscription_data={
                    "metadata": {
                        "user_id": str(request.user.id),
                        "plan_id": str(plan.id),
                        "billing_cycle": billing_cycle,
                    }
                },
            success_url="https://expiro.eu/payment-success",
            cancel_url="https://expiro.eu/payment-failed",
            # ?session_id={CHECKOUT_SESSION_ID}
            )

            return Response({
                "success": True,
                "checkout_url": checkout_session.url
            })

        except Exception as e:
            return Response({
                "success": False,
                "message": "Stripe error",
                "error": str(e)
            }, status=500)



from rest_framework.views import APIView
import stripe
from django.conf import settings
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth import get_user_model

from .models import Plan, Subscription, SubscriptionInvoice

User = get_user_model()
stripe.api_key = settings.STRIPE_SECRET_KEY


def stripe_value(obj, key, default=None):
    return getattr(obj, key, default)


def stripe_metadata(obj):
    metadata = getattr(obj, "metadata", None)

    if not metadata:
        return {}

    if hasattr(metadata, "to_dict"):
        return metadata.to_dict()

    return dict(metadata)


@csrf_exempt
def stripe_webhook(request):
    print("=== STRIPE WEBHOOK HIT ===")

    payload = request.body
    sig_header = request.META.get("HTTP_STRIPE_SIGNATURE")

    if not sig_header:
        print("❌ Missing Stripe signature")
        return HttpResponse(status=400)

    try:
        event = stripe.Webhook.construct_event(
            payload,
            sig_header,
            settings.STRIPE_WEBHOOK_SECRET,
        )
    except ValueError as e:
        print("❌ Invalid payload:", str(e))
        return HttpResponse(status=400)
    except stripe.error.SignatureVerificationError as e:
        print("❌ Signature failed:", str(e))
        return HttpResponse(status=400)

    event_type = event["type"]
    data = event["data"]["object"]

    print("✅ EVENT:", event_type)

    if event_type == "checkout.session.completed":
        if stripe_value(data, "mode") != "subscription":
            return HttpResponse(status=200)

        stripe_subscription_id = stripe_value(data, "subscription")
        stripe_customer_id = stripe_value(data, "customer")
        metadata = stripe_metadata(data)

        user_id = metadata.get("user_id")
        plan_id = metadata.get("plan_id")
        billing_cycle = metadata.get("billing_cycle")

        if not stripe_subscription_id or not user_id or not plan_id:
            print("❌ Missing checkout metadata")
            return HttpResponse(status=200)

        stripe_sub = stripe.Subscription.retrieve(stripe_subscription_id)

        user = User.objects.filter(id=user_id).first()
        plan = Plan.objects.filter(id=plan_id, is_active=True).first()

        if not user or not plan:
            print("❌ User or plan not found")
            return HttpResponse(status=200)

        sub_metadata = stripe_metadata(stripe_sub)
        if not billing_cycle:
            billing_cycle = sub_metadata.get("billing_cycle")

        current_period_end = getattr(stripe_sub, "current_period_end", None)

        if current_period_end:
            expires_at = timezone.datetime.fromtimestamp(
                current_period_end,
                tz=timezone.utc,
            )
        else:
            # fallback (important)
            if billing_cycle == Subscription.BILLING_YEARLY:
                expires_at = timezone.now() + timezone.timedelta(days=365)
            else:
                expires_at = timezone.now() + timezone.timedelta(days=30)

        subscription, _ = Subscription.objects.update_or_create(
            user=user,
            defaults={
                "plan": plan,
                "billing_cycle": billing_cycle or Subscription.BILLING_MONTHLY,
                "status": Subscription.STATUS_ACTIVE,
                "auto_renew": True,
                "started_at": timezone.now(),
                "expires_at": expires_at,
                "stripe_customer_id": stripe_customer_id,
                "stripe_subscription_id": stripe_subscription_id,
            },
        )

        amount = (
            plan.price_yearly
            if billing_cycle == Subscription.BILLING_YEARLY
            else plan.price_monthly
        )

        SubscriptionInvoice.objects.get_or_create(
            transaction_id=stripe_value(data, "id"),
            defaults={
                "user": user,
                "subscription": subscription,
                "plan": plan,
                "amount": amount or 0,
                "currency": plan.currency,
                "billing_cycle": billing_cycle or Subscription.BILLING_MONTHLY,
                "payment_method": "stripe",
                "raw_payload": data.to_dict() if hasattr(data, "to_dict") else {},
            },
        )

        print("✅ Subscription created/updated")

    elif event_type == "invoice.payment_succeeded":
        stripe_subscription_id = stripe_value(data, "subscription")

        if not stripe_subscription_id:
            return HttpResponse(status=200)

        stripe_sub = stripe.Subscription.retrieve(stripe_subscription_id)
        metadata = stripe_metadata(stripe_sub)

        user_id = metadata.get("user_id")
        plan_id = metadata.get("plan_id")
        billing_cycle = metadata.get("billing_cycle")

        user = User.objects.filter(id=user_id).first()
        plan = Plan.objects.filter(id=plan_id, is_active=True).first()

        if user and plan:
            expires_at = None
            current_period_end = stripe_value(stripe_sub, "current_period_end")
            if current_period_end:
                expires_at = timezone.datetime.fromtimestamp(
                    current_period_end,
                    tz=timezone.utc,
                )

            subscription, _ = Subscription.objects.update_or_create(
                user=user,
                defaults={
                    "plan": plan,
                    "billing_cycle": billing_cycle or Subscription.BILLING_MONTHLY,
                    "status": Subscription.STATUS_ACTIVE,
                    "auto_renew": True,
                    "expires_at": expires_at,
                    "stripe_customer_id": stripe_value(stripe_sub, "customer"),
                    "stripe_subscription_id": stripe_subscription_id,
                },
            )

            SubscriptionInvoice.objects.get_or_create(
                transaction_id=stripe_value(data, "id"),
                defaults={
                    "user": user,
                    "subscription": subscription,
                    "plan": plan,
                    "amount": (stripe_value(data, "amount_paid", 0) or 0) / 100,
                    "currency": stripe_value(data, "currency", plan.currency),
                    "billing_cycle": billing_cycle or Subscription.BILLING_MONTHLY,
                    "payment_method": "stripe",
                    "raw_payload": data.to_dict() if hasattr(data, "to_dict") else {},
                },
            )

        print("✅ Invoice payment succeeded")

    elif event_type == "invoice.payment_failed":
        Subscription.objects.filter(
            stripe_subscription_id=stripe_value(data, "subscription")
        ).update(
            status=Subscription.STATUS_PAST_DUE,
            updated_at=timezone.now(),
        )

        print("⚠️ Payment failed")

    elif event_type == "customer.subscription.updated":
        stripe_subscription_id = stripe_value(data, "id")
        stripe_status = stripe_value(data, "status")

        mapped_status = (
            Subscription.STATUS_ACTIVE
            if stripe_status in ["active", "trialing"]
            else Subscription.STATUS_PAST_DUE
            if stripe_status in ["past_due", "unpaid", "incomplete"]
            else Subscription.STATUS_CANCELLED
            if stripe_status == "canceled"
            else Subscription.STATUS_INCOMPLETE
        )

        expires_at = None
        current_period_end = stripe_value(data, "current_period_end")
        if current_period_end:
            expires_at = timezone.datetime.fromtimestamp(
                current_period_end,
                tz=timezone.utc,
            )

        Subscription.objects.filter(
            stripe_subscription_id=stripe_subscription_id
        ).update(
            status=mapped_status,
            expires_at=expires_at,
            updated_at=timezone.now(),
        )

        print("✅ Subscription updated")

    elif event_type == "customer.subscription.deleted":
        Subscription.objects.filter(
            stripe_subscription_id=stripe_value(data, "id")
        ).update(
            status=Subscription.STATUS_CANCELLED,
            auto_renew=False,
            updated_at=timezone.now(),
        )

        print("✅ Subscription cancelled")

    return HttpResponse(status=200)



class StripeSuccessAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            "success": True,
            "message": "Payment was success.",
        }, status=status.HTTP_200_OK)



class StripeCancelAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            "success": False,
            "message": "Payment was cancelled.",
        }, status=status.HTTP_200_OK)

class CancelSubscriptionAPIView(generics.GenericAPIView):
    serializer_class = SubscriptionSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request):
        subscription = Subscription.objects.filter(user=request.user).first()

        if not subscription:
            raise NotFound("No subscription found.")

        if subscription.status == Subscription.STATUS_CANCELLED:
            raise ValidationError("Already cancelled.")

        subscription.status = Subscription.STATUS_CANCELLED
        subscription.auto_renew = False
        subscription.save(update_fields=["status", "auto_renew", "updated_at"])

        return Response({
            "success": True,
            "message": "Subscription cancelled successfully.",
            "data": SubscriptionSerializer(subscription).data,
        })


class PlanRetrieveUpdateAPIView(generics.RetrieveUpdateAPIView):
    queryset = Plan.objects.all()
    serializer_class = PlanCreateUpdateSerializer
    permission_classes = [IsSuperAdmin]
    lookup_field = "id"

    def retrieve(self, request, *args, **kwargs):
        plan = self.get_object()

        return Response({
            "success": True,
            "message": "Plan fetched successfully.",
            "data": PlanSerializer(plan).data,
        }, status=status.HTTP_200_OK)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", True)
        plan = self.get_object()

        serializer = self.get_serializer(plan, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)

        updated_plan = serializer.save()

        return Response({
            "success": True,
            "message": "Plan updated successfully.",
            "data": PlanSerializer(updated_plan).data,
        }, status=status.HTTP_200_OK)


class PlanStatusUpdateAPIView(generics.UpdateAPIView):
    queryset = Plan.objects.all()
    serializer_class = PlanSerializer
    permission_classes = [IsSuperAdmin]
    lookup_field = "id"

    def patch(self, request, *args, **kwargs):
        plan = self.get_object()
        is_active = request.data.get("is_active")

        if is_active is None:
            raise ValidationError({
                "is_active": ["This field is required."]
            })

        if not isinstance(is_active, bool):
            raise ValidationError({
                "is_active": ["Value must be true or false."]
            })

        if plan.is_active == is_active:
            return Response({
                "success": False,
                "message": f"Plan is already {'active' if is_active else 'inactive'}.",
            }, status=status.HTTP_400_BAD_REQUEST)

        plan.is_active = is_active
        plan.save(update_fields=["is_active", "updated_at"])

        return Response({
            "success": True,
            "message": f"Plan {'activated' if is_active else 'deactivated'} successfully.",
            "data": PlanSerializer(plan).data,
        }, status=status.HTTP_200_OK)




class PlanRetrieveUpdateAPIView(generics.RetrieveUpdateAPIView):
    queryset = Plan.objects.all()
    serializer_class = PlanCreateUpdateSerializer
    permission_classes = [IsSuperAdmin]
    lookup_field = "id"

    def retrieve(self, request, *args, **kwargs):
        plan = self.get_object()

        return Response({
            "success": True,
            "message": "Plan fetched successfully.",
            "data": PlanSerializer(plan).data,
        }, status=status.HTTP_200_OK)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", True)
        plan = self.get_object()

        serializer = self.get_serializer(plan, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)

        updated_plan = serializer.save()

        return Response({
            "success": True,
            "message": "Plan updated successfully.",
            "data": PlanSerializer(updated_plan).data,
        }, status=status.HTTP_200_OK)


class PlanStatusUpdateAPIView(generics.UpdateAPIView):
    queryset = Plan.objects.all()
    serializer_class = PlanSerializer
    permission_classes = [IsSuperAdmin]
    lookup_field = "id"

    def patch(self, request, *args, **kwargs):
        plan = self.get_object()
        is_active = request.data.get("is_active")

        if is_active is None:
            raise ValidationError({
                "is_active": ["This field is required."]
            })

        if not isinstance(is_active, bool):
            raise ValidationError({
                "is_active": ["Value must be true or false."]
            })

        if plan.is_active == is_active:
            return Response({
                "success": False,
                "message": f"Plan is already {'active' if is_active else 'inactive'}.",
            }, status=status.HTTP_400_BAD_REQUEST)

        plan.is_active = is_active
        plan.save(update_fields=["is_active", "updated_at"])

        return Response({
            "success": True,
            "message": f"Plan {'activated' if is_active else 'deactivated'} successfully.",
            "data": PlanSerializer(plan).data,
        }, status=status.HTTP_200_OK)


class CancelSubscriptionAPIView(generics.GenericAPIView):
    serializer_class = MySubscriptionSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        subscription = Subscription.objects.select_related("plan").filter(
            user=request.user,
            status=Subscription.STATUS_ACTIVE,
        ).first()

        if not subscription:
            raise NotFound("No active subscription found.")

        if subscription.plan.plan_type == Plan.PLAN_FREE:
            raise ValidationError("Free plan does not need cancellation.")

        stripe_subscription_id = subscription.stripe_subscription_id

        if not stripe_subscription_id:
            raise ValidationError(
                "Stripe subscription ID not found. This subscription was not activated through Stripe."
            )

        try:
            stripe.api_key = settings.STRIPE_SECRET_KEY

            # Cancel at period end. Recommended for SaaS.
            stripe.Subscription.modify(
                stripe_subscription_id,
                cancel_at_period_end=True,
            )

            subscription.auto_renew = False
            subscription.status = Subscription.STATUS_CANCELLED
            subscription.save(update_fields=[
                "auto_renew",
                "status",
                "updated_at",
            ])

            return Response({
                "success": True,
                "message": "Subscription cancellation scheduled successfully.",
                "data": self.get_serializer(subscription).data,
            }, status=status.HTTP_200_OK)

        except stripe.error.StripeError as exc:
            return Response({
                "success": False,
                "message": "Stripe cancellation failed.",
                "errors": {
                    "stripe": [str(exc)]
                }
            }, status=status.HTTP_400_BAD_REQUEST)

# views.py

from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError

from common.permissions import IsSuperAdmin
from .models import Plan


class PlanDeleteAPIView(generics.DestroyAPIView):
    queryset = Plan.objects.all()
    permission_classes = [IsSuperAdmin]
    lookup_field = "id"

    def destroy(self, request, *args, **kwargs):
        plan = self.get_object()

        # Prevent deleting free plan (optional)
        if plan.plan_type == Plan.PLAN_FREE:
            raise ValidationError("Free plan cannot be deleted.")

        # Prevent deleting if subscriptions exist (recommended)
        if plan.subscriptions.exists():
            raise ValidationError(
                "Cannot delete this plan because users are subscribed to it."
            )

        plan.delete()

        return Response({
            "success": True,
            "message": "Plan deleted successfully.",
        }, status=status.HTTP_200_OK)