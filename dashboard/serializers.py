from rest_framework import serializers
# from 
from accounts.models import User
from products.models import ProductUnitLabel
from rest_framework import serializers
from accounts.models import User

class MetricComparisonSerializer(serializers.Serializer):
    current = serializers.IntegerField()
    last_week = serializers.IntegerField()
    difference = serializers.IntegerField()
    percentage_change = serializers.FloatField(allow_null=True)


class DashboardAnalyticsSerializer(serializers.Serializer):
    total_products = MetricComparisonSerializer()
    expiring_soon = MetricComparisonSerializer()
    low_stock = MetricComparisonSerializer()
    waste_prevented = MetricComparisonSerializer()



class ProductMonthlyStatusLineChartSerializer(serializers.Serializer):
    labels = serializers.ListField(child=serializers.CharField())
    safe = serializers.ListField(child=serializers.IntegerField())
    expiring_soon = serializers.ListField(child=serializers.IntegerField())
    urgent = serializers.ListField(child=serializers.IntegerField())
    y_axis = serializers.DictField()





class DashboardAnalyticsSerializer(serializers.Serializer):
    total_user = serializers.IntegerField()
    total_profit = serializers.DecimalField(max_digits=14, decimal_places=2)
    total_claim = serializers.IntegerField()
    new_customer = serializers.IntegerField()







class AdminListSerializer(serializers.ModelSerializer):
    total_staff_added = serializers.IntegerField(read_only=True)

    current_plan_name = serializers.CharField(read_only=True, allow_null=True)
    current_plan_type = serializers.CharField(read_only=True, allow_null=True)
    current_plan_price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        read_only=True,
        allow_null=True,
    )
    current_billing_cycle = serializers.CharField(read_only=True, allow_null=True)
    current_subscription_status = serializers.CharField(read_only=True, allow_null=True)

    image = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "name",
            "email",
            "phone",
            "shop_category",
            "role",
            "image",
            "is_active",
            "date_joined",
            "total_staff_added",
            "current_plan_name",
            "current_plan_type",
            "current_plan_price",
            "current_billing_cycle",
            "current_subscription_status",
        ]

    def get_image(self, obj):
        request = self.context.get("request")

        profile = getattr(obj, "profile", None)
        if not profile:
            return None

        image = getattr(profile, "profile_image", None)
        if not image:
            return None

        try:
            image_url = image.url
        except Exception:
            return None

        return request.build_absolute_uri(image_url) if request else image_url



from products.models import (
    ProductUnitLabel,
    ProductUnitStatusChoices,
)
class RecentActivitySerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    product = serializers.CharField(source="product.name")
    price = serializers.DecimalField(source="product.price", max_digits=12, decimal_places=2)

    tracking_no = serializers.CharField(source="batch.batch_code", allow_null=True)
    unique_barcode = serializers.CharField()

    action = serializers.SerializerMethodField()
    quantity = serializers.SerializerMethodField()

    class Meta:
        model = ProductUnitLabel
        fields = [
            "user",
            "product",
            "quantity",
            "action",
            "created_at",
            "tracking_no",
            "unique_barcode",
            "price",
        ]

    # ------------------------
    # USER FIX
    # ------------------------
    def get_user(self, obj):
        if obj.sold_by:
            return obj.sold_by.get_full_name()

        if obj.product and obj.product.created_by:
            return obj.product.created_by.get_full_name()

        return "-"

    # ------------------------
    # ACTION FIX (IMPORTANT)
    # ------------------------
    def get_action(self, obj):
        if obj.status == ProductUnitStatusChoices.SOLD:
            return "sold"

        if obj.status == ProductUnitStatusChoices.OPENED:
            return "opened"

        if obj.status == ProductUnitStatusChoices.REMOVED:
            return "removed"

        return "created"

    # ------------------------
    # QUANTITY FIX
    # ------------------------
    def get_quantity(self, obj):
        return 1

from rest_framework import serializers
from subscriptions.models import Subscription


class RecentSubscriptionSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.name", read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)
    plan_type = serializers.CharField(source="plan.name", read_only=True)
    plan_code = serializers.CharField(source="plan.code", read_only=True)
    plan_price = serializers.DecimalField(source="plan.price", max_digits=12, decimal_places=2, read_only=True)
    # revenue = serializers.SerializerMethodField()

    class Meta:
        model = Subscription
        fields = [
            "id",
            "user_name",
            "user_email",
            "plan_type",
            "plan_code",
            "plan_price",
            "status",
            "start_date",
            "end_date",
            # "revenue",
            "created_at",
        ]

    def get_revenue(self, obj):
        invoice = getattr(obj, "invoices", None)
        if invoice:
            invoice = invoice.filter(status="paid").order_by("-created_at").first()
            if invoice:
                return invoice.amount
        return getattr(obj.plan, "price", None)