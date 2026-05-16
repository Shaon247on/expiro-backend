from decimal import Decimal

from rest_framework import serializers

from .models import Plan, Subscription, SubscriptionInvoice


class PlanSerializer(serializers.ModelSerializer):
    display_price = serializers.SerializerMethodField()

    class Meta:
        model = Plan
        fields = [
            "id",
            "name",
            "plan_type",
            "currency",
            "price_monthly",
            "price_yearly",
            "display_price",
            "products_limit",
            "users_limit",
            "locations_limit",
            "monthly_sales_limit",
            "alerts_per_week",
            "traceability",
            "support",
            "features",
            "is_recommended",
            "is_active",
            "sort_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_display_price(self, obj):
        if obj.plan_type == Plan.PLAN_FREE:
            return "Free"

        if obj.plan_type == Plan.PLAN_ENTERPRISE:
            return "Custom quote"

        return {
            "monthly": obj.price_monthly,
            "yearly": obj.price_yearly,
        }


class PlanCreateUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Plan
        fields = [
            "name",
            "plan_type",
            "currency",
            "price_monthly",
            "price_yearly",
            "products_limit",
            "users_limit",
            "locations_limit",
            "monthly_sales_limit",
            "alerts_per_week",
            "traceability",
            "support",
            "features",
            "is_recommended",
            "is_active",
            "sort_order",
            "stripe_monthly_price_id",
            "stripe_yearly_price_id",
        ]

    def validate_name(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError("Plan name is required.")
        return value.strip()

    def validate_currency(self, value):
        if not value:
            return "eur"

        value = value.lower().strip()

        if len(value) != 3:
            raise serializers.ValidationError("Currency must be a valid 3-letter code, for example EUR.")

        return value

    def validate_features(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("Features must be a list.")

        if len(value) == 0:
            raise serializers.ValidationError("At least one feature is required.")

        cleaned = []

        for feature in value:
            if not isinstance(feature, str):
                raise serializers.ValidationError("Each feature must be text.")

            feature = feature.strip()

            if not feature:
                raise serializers.ValidationError("Feature text cannot be empty.")

            cleaned.append(feature)

        return cleaned

    def validate(self, attrs):
        instance = self.instance

        plan_type = attrs.get("plan_type") or getattr(instance, "plan_type", None)
        price_monthly = attrs.get("price_monthly", getattr(instance, "price_monthly", None))
        price_yearly = attrs.get("price_yearly", getattr(instance, "price_yearly", None))

        if price_monthly is not None and price_monthly < Decimal("0.00"):
            raise serializers.ValidationError({
                "price_monthly": "Monthly price cannot be negative."
            })

        if price_yearly is not None and price_yearly < Decimal("0.00"):
            raise serializers.ValidationError({
                "price_yearly": "Yearly price cannot be negative."
            })

        if plan_type == Plan.PLAN_FREE:
            attrs["price_monthly"] = Decimal("0.00")
            attrs["price_yearly"] = Decimal("0.00")
            attrs["traceability"] = False

            if attrs.get("products_limit") is None:
                attrs["products_limit"] = 30

            if attrs.get("users_limit") is None:
                attrs["users_limit"] = 1

            if attrs.get("alerts_per_week") is None:
                attrs["alerts_per_week"] = 3

        elif plan_type == Plan.PLAN_ENTERPRISE:
            attrs["price_monthly"] = None
            attrs["price_yearly"] = None
            attrs["products_limit"] = None
            attrs["users_limit"] = None
            attrs["locations_limit"] = None
            attrs["monthly_sales_limit"] = None
            attrs["alerts_per_week"] = None
            attrs["traceability"] = True

        else:
            if price_monthly is None or price_monthly <= Decimal("0.00"):
                raise serializers.ValidationError({
                    "price_monthly": "Paid plans must have a monthly price greater than 0."
                })

            if price_yearly is not None and price_yearly <= Decimal("0.00"):
                raise serializers.ValidationError({
                    "price_yearly": "Yearly price must be greater than 0 when provided."
                })

        return attrs


class SubscriptionSerializer(serializers.ModelSerializer):
    plan = PlanSerializer(read_only=True)

    class Meta:
        model = Subscription
        fields = [
            "id",
            "plan",
            "billing_cycle",
            "status",
            "started_at",
            "expires_at",
            "auto_renew",
            "stripe_customer_id",
            "stripe_subscription_id",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class SubscriptionInvoiceSerializer(serializers.ModelSerializer):
    plan = PlanSerializer(read_only=True)

    class Meta:
        model = SubscriptionInvoice
        fields = [
            "id",
            "plan",
            "amount",
            "currency",
            "billing_cycle",
            "payment_method",
            "transaction_id",
            "created_at",
        ]
        read_only_fields = fields


class CreateCheckoutSessionSerializer(serializers.Serializer):
    plan_type = serializers.ChoiceField(choices=Plan.PLAN_TYPE_CHOICES)
    billing_cycle = serializers.ChoiceField(
        choices=Subscription.BILLING_CHOICES,
        required=False,
        default=Subscription.BILLING_MONTHLY,
    )

    def validate(self, attrs):
        plan_type = attrs["plan_type"]
        billing_cycle = attrs["billing_cycle"]

        plan = Plan.objects.filter(
            plan_type=plan_type,
            is_active=True,
        ).first()

        if not plan:
            raise serializers.ValidationError({
                "plan_type": "Selected plan is not available."
            })

        if plan.plan_type == Plan.PLAN_ENTERPRISE:
            raise serializers.ValidationError({
                "plan_type": "Enterprise plan requires custom quote. Please contact sales."
            })

        if plan.plan_type == Plan.PLAN_FREE:
            if billing_cycle != Subscription.BILLING_MONTHLY:
                raise serializers.ValidationError({
                    "billing_cycle": "Free plan only supports monthly billing."
                })

            attrs["plan"] = plan
            attrs["price"] = Decimal("0.00")
            attrs["requires_payment"] = False
            return attrs

        price = (
            plan.price_yearly
            if billing_cycle == Subscription.BILLING_YEARLY
            else plan.price_monthly
        )

        stripe_price_id = (
            plan.stripe_yearly_price_id
            if billing_cycle == Subscription.BILLING_YEARLY
            else plan.stripe_monthly_price_id
        )

        if price is None or price <= 0:
            raise serializers.ValidationError({
                "billing_cycle": "Price is not configured for selected billing cycle."
            })

        attrs["plan"] = plan
        attrs["price"] = price
        attrs["stripe_price_id"] = stripe_price_id
        attrs["requires_payment"] = True

        return attrs

class SubscribeSerializer(serializers.Serializer):
    plan_type = serializers.ChoiceField(choices=Plan.PLAN_TYPE_CHOICES)
    billing_cycle = serializers.ChoiceField(
        choices=Subscription.BILLING_CHOICES,
        required=False,
        default=Subscription.BILLING_MONTHLY,
    )

    def validate(self, attrs):
        plan_type = attrs["plan_type"]
        billing_cycle = attrs["billing_cycle"]

        plan = Plan.objects.filter(
            plan_type=plan_type,
            is_active=True,
        ).first()

        if not plan:
            raise serializers.ValidationError({
                "plan_type": "Selected plan is not available."
            })

        if plan.plan_type == Plan.PLAN_ENTERPRISE:
            raise serializers.ValidationError({
                "plan_type": "Enterprise plan requires custom quotation. Please contact sales."
            })

        if plan.plan_type == Plan.PLAN_FREE:
            if billing_cycle != Subscription.BILLING_MONTHLY:
                raise serializers.ValidationError({
                    "billing_cycle": "Free plan only supports monthly billing."
                })

            attrs["plan"] = plan
            attrs["requires_payment"] = False
            return attrs

        price = (
            plan.price_yearly
            if billing_cycle == Subscription.BILLING_YEARLY
            else plan.price_monthly
        )

        if price is None or price <= 0:
            raise serializers.ValidationError({
                "billing_cycle": "Price is not configured for selected billing cycle."
            })

        attrs["plan"] = plan
        attrs["price"] = price
        attrs["requires_payment"] = True
        return attrs


class MySubscriptionSerializer(serializers.ModelSerializer):
    plan_id = serializers.UUIDField(source="plan.id", read_only=True)
    plan_name = serializers.CharField(source="plan.name", read_only=True)
    plan_type = serializers.CharField(source="plan.plan_type", read_only=True)
    price = serializers.SerializerMethodField()

    class Meta:
        model = Subscription
        fields = [
            "id",
            "plan_id",
            "plan_name",
            "plan_type",
            "billing_cycle",
            "price",
            "status",
            "started_at",
            "expires_at",
            "auto_renew",
        ]

    def get_price(self, obj):
        invoice = obj.invoices.order_by("-created_at").first()
        if invoice:
            return float(invoice.amount)
        return None