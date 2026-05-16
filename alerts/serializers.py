from django.utils.timesince import timesince
from django.utils import timezone
from rest_framework import serializers
from alerts.models import ProductNotification

from django.utils import timezone
from django.utils.timesince import timesince
from rest_framework import serializers

from .models import ProductNotification




class DashboardSummarySerializer(serializers.Serializer):
    summary = serializers.DictField()
    snapshot_date = serializers.DateField()
    comparison_date = serializers.DateField()




class ProductNotificationSerializer(serializers.ModelSerializer):

    product_id = serializers.SerializerMethodField()
    batch_id = serializers.SerializerMethodField()

    product_name = serializers.CharField(
        source="product.name",
        read_only=True
    )

    time_ago = serializers.SerializerMethodField()

    category_img = serializers.SerializerMethodField()

    class Meta:
        model = ProductNotification

        fields = [
            "id",
            "product_id",
            "batch_id",
            "product_name",
            "notification_type",
            "title",
            "message",
            "is_read",
            "created_at",
            "time_ago",
            "category_img",
        ]

        read_only_fields = fields

    def get_product_id(self, obj):
        return str(obj.product.id) if obj.product else None

    def get_batch_id(self, obj):
        return str(obj.batch.id) if obj.batch else None

    def get_time_ago(self, obj):

        if not obj.created_at:
            return None

        value = timesince(
            obj.created_at,
            timezone.now()
        )

        return f"{value.split(',')[0]} ago"

    def get_category_img(self, obj):

        try:
            category = obj.product.category if obj.product else None

            if category and category.image:
                return category.image.url

        except Exception:
            return None

        return None


class ProductNotificationDetaislsSerializer(serializers.ModelSerializer):

    product_id = serializers.SerializerMethodField()

    batch_id = serializers.SerializerMethodField()

    product_name = serializers.CharField(
        source="product.name",
        read_only=True
    )

    status = serializers.SerializerMethodField()

    target = serializers.SerializerMethodField()

    category_name = serializers.CharField(
        source="product.category.name",
        read_only=True
    )

    time_ago = serializers.SerializerMethodField()

    category_img = serializers.SerializerMethodField()

    class Meta:
        model = ProductNotification

        fields = [
            "id",
            "product_id",
            "batch_id",
            "product_name",
            "status",
            "target",
            "notification_type",
            "title",
            "message",
            "is_read",
            "created_at",
            "time_ago",
            "category_name",
            "category_img",
        ]

        read_only_fields = fields

    def get_product_id(self, obj):
        return str(obj.product.id) if obj.product else None

    def get_batch_id(self, obj):
        return str(obj.batch.id) if obj.batch else None

    def get_time_ago(self, obj):

        if not obj.created_at:
            return None

        value = timesince(
            obj.created_at,
            timezone.now()
        )

        return f"{value.split(',')[0]} ago"

    def get_status(self, obj):
        return obj.notification_type

    def get_target(self, obj):

        return {
            "screen": "product_batch_detail",
            "product_id": (
                str(obj.product.id)
                if obj.product else None
            ),
            "batch_id": (
                str(obj.batch.id)
                if obj.batch else None
            ),
            "status": obj.notification_type,
        }

    def get_category_img(self, obj):

        try:
            category = obj.product.category if obj.product else None

            if category and category.image:
                return category.image.url

        except Exception:
            return None

        return None