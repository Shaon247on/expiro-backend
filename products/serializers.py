


from rest_framework import serializers
from products.models import ProductCategory


from rest_framework import serializers
from products.models import ProductCategory
from products.models import Product, ProductCategory, ProductStatusChoices

from products.models import ProductBatch, BatchStatusChoices
from rest_framework import serializers
from products.models import Product, ProductBatch, ProductUnitLabel,ProductOpenProof
from products.services import generate_batch_and_labels

from products.models import Product, ProductUnitLabel, ProductBatch, ProductOpenProof
from rest_framework import serializers
from products.models import Product, ProductBatch, ProductUnitLabel
from products.services import generate_batch_and_labels
from django.utils import timezone
from .models import ProductOpenProof
from accounts.models import RoleChoices
from subscriptions.limits import check_limit




class ProductCategorySerializer(serializers.ModelSerializer):

    image = serializers.ImageField(
        required=False,
        allow_null=True
    )

    class Meta:
        model = ProductCategory
        fields = "__all__"
        read_only_fields = (
            "id",
            "slug",
            "created_by",
        )

    def validate_name(self, value):
        request = self.context.get("request")

        if not request:
            return value

        user = request.user

        value = value.strip()

        exists = ProductCategory.objects.filter(
            created_by=user,
            name__iexact=value
        ).exists()

        if self.instance:
            exists = ProductCategory.objects.filter(
                created_by=user,
                name__iexact=value
            ).exclude(id=self.instance.id).exists()

        if exists:
            raise serializers.ValidationError(
                "Category already exists."
            )

        return value

    def create(self, validated_data):
        return ProductCategory.objects.create(**validated_data)

    def update(self, instance, validated_data):

        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        instance.save()

        return instance

class ProductCategoryListSerializer(serializers.ModelSerializer):
    image = serializers.SerializerMethodField()
    total_products = serializers.IntegerField(read_only=True)

    class Meta:
        model = ProductCategory
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "image",
            "total_products",
            "created_at",
            "updated_at",
        ]

    def get_image(self, obj):
        try:
            return obj.image.url if obj.image else None
        except Exception:
            return None


# product serializers

class ProductUnitLabelSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductUnitLabel
        fields = [
            "id",
            "unit_number",
            "unique_barcode",
            "status",
            "opened_at",
            "opened_expiry_date",
            "sold_by",
            "sold_at",
            "removed_at",
            "created_at",
        ]


class ProductBatchSerializer(serializers.ModelSerializer):
    counts = serializers.SerializerMethodField()

    total_unit_labels = serializers.SerializerMethodField()

    class Meta:
        model = ProductBatch

        fields = [
            "id",
            "batch_code",
            "received_quantity",
            "available_quantity",
            "purchase_date",
            "expiry_date",
            "status",
            "unit_price",
            "created_at",
            "updated_at",
            "total_unit_labels",
            "counts",
        ]
        read_only_fields = [
            "id",
            "batch_code",
            "status",
            "available_quantity",  
            "created_at",
            "updated_at",
        ]

    def get_total_unit_labels(self, obj):
        return obj.unit_labels.count()

    def get_counts(self, obj):
        return {
            "available_units_count": obj.unit_labels.filter(
                status=ProductUnitStatusChoices.AVAILABLE
            ).count(),

            "opened_units_count": obj.unit_labels.filter(
                status=ProductUnitStatusChoices.OPENED
            ).count(),

            "sold_units_count": obj.unit_labels.filter(
                status=ProductUnitStatusChoices.SOLD
            ).count(),

            "removed_units_count": obj.unit_labels.filter(
                status=ProductUnitStatusChoices.REMOVED
            ).count(),

            "expired_units_count": obj.unit_labels.filter(
                status=ProductUnitStatusChoices.EXPIRED
            ).count(),
        }

        
class ProductBatchUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductBatch
        fields = [
            "received_quantity",
            "available_quantity",
            "purchase_date",
            "expiry_date",
            "status",
            "unit_price",
        ]

    def validate_received_quantity(self, value):
        if value is not None and value < 1:
            raise serializers.ValidationError("Received quantity must be at least 1.")
        return value

    def validate_available_quantity(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError("Available quantity cannot be negative.")
        return value

    def validate_unit_price(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError("Unit price cannot be negative.")
        return value

    def validate(self, attrs):
        purchase_date = attrs.get("purchase_date", getattr(self.instance, "purchase_date", None))
        expiry_date = attrs.get("expiry_date", getattr(self.instance, "expiry_date", None))
        received_quantity = attrs.get("received_quantity", getattr(self.instance, "received_quantity", None))
        available_quantity = attrs.get("available_quantity", getattr(self.instance, "available_quantity", None))

        if purchase_date and expiry_date and expiry_date < purchase_date:
            raise serializers.ValidationError({
                "expiry_date": ["Expiry date cannot be earlier than purchase date."]
            })

        if (
            received_quantity is not None
            and available_quantity is not None
            and available_quantity > received_quantity
        ):
            raise serializers.ValidationError({
                "available_quantity": ["Available quantity cannot be greater than received quantity."]
            })

        status_value = attrs.get("status")
        allowed_statuses = [
            BatchStatusChoices.AVAILABLE,
            BatchStatusChoices.OPENED,
            BatchStatusChoices.SOLD_OUT,
            BatchStatusChoices.REMOVED,
            BatchStatusChoices.EXPIRED,
        ]

        if status_value and status_value not in allowed_statuses:
            raise serializers.ValidationError({
                "status": ["Invalid batch status."]
            })

        return attrs

    def validate(self, attrs):
        purchase_date = attrs.get("purchase_date", getattr(self.instance, "purchase_date", None))
        expiry_date = attrs.get("expiry_date", getattr(self.instance, "expiry_date", None))
        received_quantity = attrs.get("received_quantity", getattr(self.instance, "received_quantity", None))
        available_quantity = attrs.get("available_quantity", getattr(self.instance, "available_quantity", None))

        if purchase_date and expiry_date and expiry_date < purchase_date:
            raise serializers.ValidationError({
                "expiry_date": ["Expiry date cannot be earlier than purchase date."]
            })

        if (
            received_quantity is not None
            and available_quantity is not None
            and available_quantity > received_quantity
        ):
            raise serializers.ValidationError({
                "available_quantity": ["Available quantity cannot be greater than received quantity."]
            })

        status_value = attrs.get("status")
        allowed_statuses = [
            BatchStatusChoices.AVAILABLE,
            BatchStatusChoices.OPENED,
            BatchStatusChoices.SOLD_OUT,
            BatchStatusChoices.REMOVED,
            BatchStatusChoices.EXPIRED,  # add this if batch can be expired
        ]

        if status_value and status_value not in allowed_statuses:
            raise serializers.ValidationError({
                "status": ["Invalid batch status."]
            })

        return attrs






class ProductCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = "__all__"
        extra_kwargs = {
            "is_deleted": {"read_only": True},
            "created_by": {"read_only": True},
            "status": {"read_only": True},
        }

    def validate_barcode(self, value):
        if not value:
            return value

        value = value.strip().upper()

        qs = Product.objects.filter(
            barcode__iexact=value,
            is_deleted=False
        )

        if self.instance:
            qs = qs.exclude(id=self.instance.id)

        if qs.exists():
            raise serializers.ValidationError("This barcode already exists.")

        return value

    def create(self, validated_data):
        request = self.context["request"]
        validated_data["created_by"] = request.user
        return super().create(validated_data)



class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    category_image = serializers.SerializerMethodField()

    products_status = serializers.CharField(read_only=True)
    active_expiry_date = serializers.DateField(read_only=True)

    total_unit_labels = serializers.SerializerMethodField()

    batches = ProductBatchSerializer(many=True, read_only=True)
    unit_labels = ProductUnitLabelSerializer(many=True, read_only=True)
    barcode = serializers.CharField(required=False, allow_null=True, allow_blank=True)

    # counts = serializers.SerializerMethodField()

    class Meta:
        model = Product

        fields = [
            "id",
            "category",
            "category_name",
            "category_image",
            "name",
            "barcode",
            "quantity",
            "purchase_date",
            "expiry_date",
            "track_open_expiry_days",
            "open_expiry_days",
            "labels_print_confirmed",
            "status",
            "price",
            "description",
            "created_by",
            "products_status",
            "active_expiry_date",
            "total_unit_labels",
            # "counts",
            "batches",
            "unit_labels",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "status",
            "products_status",
            "active_expiry_date",
            "total_unit_labels",
            "counts",
            "batches",
            "unit_labels",
            "created_at",
            "updated_at",
        ]


    def create(self, validated_data):

        request = self.context["request"]

        check_limit(
            user=request.user,
            field_name="products_limit",
            model=Product,
            filter_kwargs={
                "created_by": request.user,
                "is_deleted": False,
            }
        )

        barcode = validated_data.get("barcode")

        if barcode:
            validated_data["barcode"] = barcode.strip().upper()

        return Product.objects.create(**validated_data)


    def get_category_image(self, obj):
        try:
            return (
                obj.category.image.url
                if obj.category and obj.category.image
                else None
            )
        except Exception:
            return None

    def get_total_unit_labels(self, obj):
        if hasattr(obj, "total_unit_labels"):
            return obj.total_unit_labels

        return obj.unit_labels.count()

    def get_counts(self, obj):
        return {
            "available_units_count": obj.unit_labels.filter(
                status=ProductUnitStatusChoices.AVAILABLE
            ).count(),

            "opened_units_count": obj.unit_labels.filter(
                status=ProductUnitStatusChoices.OPENED
            ).count(),

            "sold_units_count": obj.unit_labels.filter(
                status=ProductUnitStatusChoices.SOLD
            ).count(),

            "removed_units_count": obj.unit_labels.filter(
                status=ProductUnitStatusChoices.REMOVED
            ).count(),

            "expired_units_count": obj.unit_labels.filter(
                status=ProductUnitStatusChoices.EXPIRED
            ).count(),
        }

    def validate(self, attrs):
        quantity = attrs.get(
            "quantity",
            getattr(self.instance, "quantity", None)
        )

        if quantity is not None and quantity < 1:
            raise serializers.ValidationError({
                "quantity": "Quantity must be at least 1."
            })

        return attrs

    def validate_barcode(self, value):
        request = self.context.get("request")

        # ✅ IMPORTANT: skip validation on GET/list context
        if request and request.method in ["GET", "HEAD", "OPTIONS"]:
            return value

        if not value:
            return value

        value = value.strip().upper()

        qs = Product.objects.filter(
            barcode__iexact=value,
            is_deleted=False
        )

        if self.instance:
            qs = qs.exclude(id=self.instance.id)

        if qs.exists():
            raise serializers.ValidationError(
                "This barcode already exists."
            )

        return value

    # def create(self, validated_data):
    #     barcode = validated_data.get("barcode")

    #     if barcode:
    #         validated_data["barcode"] = barcode.strip().upper()

    #     return Product.objects.create(**validated_data)

    def update(self, instance, validated_data):
        if validated_data.get("barcode"):
            validated_data["barcode"] = (
                validated_data["barcode"]
                .strip()
                .upper()
            )

        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        instance.save()

        return instance


class ProductUnitLabelSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductUnitLabel
        fields = [
            "id",
            "unit_number",
            "unique_barcode",
            "status",
            "opened_at",
            "opened_expiry_date",
            "sold_at",
            "removed_at",
            "created_at",
        ]




class ProductListSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    category_image = serializers.SerializerMethodField()
    products_status = serializers.CharField(read_only=True)
    active_expiry_date = serializers.DateField(read_only=True)
    total_unit_labels = serializers.SerializerMethodField()
    batches = ProductBatchSerializer(many=True, read_only=True)
    unit_labels = ProductUnitLabelSerializer(many=True, read_only=True)
    batch_count = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "category",
            "category_name",
            "category_image",
            "name",
            "barcode",
            "quantity",
            "purchase_date",
            "expiry_date",
            "track_open_expiry_days",
            "open_expiry_days",
            "labels_print_confirmed",
            "status",
            "price",
            "description",
            "created_by",
            "products_status",
            "active_expiry_date",
            "total_unit_labels",
            "batches",
            "unit_labels",
            "batch_count",
            "created_at",
            "updated_at",
        ]

    def get_category_image(self, obj):
        try:
            return obj.category.image.url if obj.category and obj.category.image else None
        except Exception:
            return None

    def get_total_unit_labels(self, obj):
        if hasattr(obj, "total_unit_labels"):
            return obj.total_unit_labels
        return obj.unit_labels.count()

    def get_batch_count(self, obj):
        if hasattr(obj, "batch_count"):
            return obj.batch_count
        return obj.batches.count() 


class ProductBatchSummarySerializer(serializers.ModelSerializer):
    total_unit_labels = serializers.SerializerMethodField()

    class Meta:
        model = ProductBatch
        fields = [
            "id",
            "batch_code",
            "received_quantity",
            "available_quantity",
            "purchase_date",
            "expiry_date",
            "status",
            "unit_price",
            "created_at",
            "updated_at",
            "total_unit_labels",
        ]

    def get_total_unit_labels(self, obj):
        return obj.unit_labels.count()


# class ProductDetailSerializer(serializers.ModelSerializer):
#     category_name = serializers.CharField(source="category.name", read_only=True)
#     category_image = serializers.SerializerMethodField()
#     products_status = serializers.CharField(read_only=True)
#     active_expiry_date = serializers.DateField(read_only=True)
#     total_unit_labels = serializers.SerializerMethodField()
#     batches = serializers.SerializerMethodField()
#     counts = serializers.SerializerMethodField() 

#     class Meta:
#         model = Product
#         fields = [
#             "id",
#             "category",
#             "category_name",
#             "category_image",
#             "name",
#             "barcode",
#             "quantity",
#             "purchase_date",
#             "expiry_date",
#             "track_open_expiry_days",
#             "open_expiry_days",
#             "labels_print_confirmed",
#             "status",
#             "price",
#             "description",
#             "created_by",
#             "products_status",
#             "active_expiry_date",
#             "total_unit_labels",
#             "batches",
#             "counts",
#             "created_at",
#             "updated_at",
#         ]

#     def get_counts(self, obj):
#         return {
#             "available_units_count": obj.unit_labels.filter(
#                 status=ProductUnitStatusChoices.AVAILABLE
#             ).count(),

#             "opened_units_count": obj.unit_labels.filter(
#                 status=ProductUnitStatusChoices.OPENED
#             ).count(),

#             "sold_units_count": obj.unit_labels.filter(
#                 status=ProductUnitStatusChoices.SOLD
#             ).count(),

#             "removed_units_count": obj.unit_labels.filter(
#                 status=ProductUnitStatusChoices.REMOVED
#             ).count(),

#             "expired_units_count": obj.unit_labels.filter(
#                 status=ProductUnitStatusChoices.EXPIRED
#             ).count(),
#         }

#         return [
#             {
#                 "id": b.id,
#                 "batch_code": b.batch_code,
#                 "received_quantity": b.received_quantity,
#                 "available_quantity": b.available_quantity,
#                 "purchase_date": b.purchase_date,
#                 "expiry_date": b.expiry_date,
#                 "status": b.status,
#                 "unit_price": b.unit_price,
#                 "created_at": b.created_at,
#                 "updated_at": b.updated_at,
#                 "total_unit_labels": b.received_quantity,

#                 # ✔ ADDED FIELD
#                 "batch_count": batch_count,
#             }
#             for b in obj.batches.all()
#         ]
#     def get_category_image(self, obj):
#         image = getattr(obj.category, "image", None)
#         if not image:
#             return None
#         try:
#             return image.url
#         except Exception:
#             return None

#     def get_total_unit_labels(self, obj):
#         return obj.unit_labels.count() if hasattr(obj, "unit_labels") else 0

class ProductDetailSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(
        source="category.name",
        read_only=True
    )

    category_image = serializers.SerializerMethodField()

    products_status = serializers.CharField(read_only=True)

    active_expiry_date = serializers.DateField(read_only=True)

    total_unit_labels = serializers.SerializerMethodField()

    batches = serializers.SerializerMethodField()


    class Meta:
        model = Product

        fields = [
            "id",
            "category",
            "category_name",
            "category_image",
            "name",
            "barcode",
            "quantity",
            "purchase_date",
            "expiry_date",
            "track_open_expiry_days",
            "open_expiry_days",
            "labels_print_confirmed",
            "status",
            "price",
            "description",
            "created_by",
            "products_status",
            "active_expiry_date",
            "total_unit_labels",
            "batches",
            "created_at",
            "updated_at",
        ]

    def get_category_image(self, obj):
        image = getattr(obj.category, "image", None)

        if not image:
            return None

        try:
            return image.url
        except Exception:
            return None

    def get_total_unit_labels(self, obj):
        return obj.unit_labels.count()

    # ✅ PRODUCT COUNTS
    def get_counts(self, obj):
        return {
            "available_units_count": obj.unit_labels.filter(
                status=ProductUnitStatusChoices.AVAILABLE
            ).count(),

            "opened_units_count": obj.unit_labels.filter(
                status=ProductUnitStatusChoices.OPENED
            ).count(),

            "sold_units_count": obj.unit_labels.filter(
                status=ProductUnitStatusChoices.SOLD
            ).count(),

            "removed_units_count": obj.unit_labels.filter(
                status=ProductUnitStatusChoices.REMOVED
            ).count(),

            "expired_units_count": obj.unit_labels.filter(
                status=ProductUnitStatusChoices.EXPIRED
            ).count(),
        }

    # ✅ BATCHES
    def get_batches(self, obj):
        return ProductBatchSerializer(
            obj.batches.all(),
            many=True
        ).data

        

class ProductScanSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    batches = ProductBatchSerializer(many=True, read_only=True)
    products_status = serializers.CharField(read_only=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "barcode",
            "price",
            "category",
            "category_name",
            "status",
            "products_status",
            "expiry_date",
            "batches",
        ]

class ProductBatchDetailSerializer(serializers.ModelSerializer):
    product_id = serializers.UUIDField(source="product.id", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    unit_labels = ProductUnitLabelSerializer(many=True, read_only=True)
    total_unit_labels = serializers.SerializerMethodField()

    class Meta:
        model = ProductBatch
        fields = [
            "id",
            "product_id",
            "product_name",
            "batch_code",
            "received_quantity",
            "available_quantity",
            "purchase_date",
            "expiry_date",
            "status",
            "unit_price",
            "created_at",
            "updated_at",
            "total_unit_labels",
            "unit_labels",
        ]

    def get_total_unit_labels(self, obj):
        return obj.unit_labels.count()

# class ProductBatchCreateSerializer(serializers.ModelSerializer):
#     class Meta:
#         model = ProductBatch
#         fields = [
#             "received_quantity",
#             "purchase_date",
#             "expiry_date",
#             "unit_price",
#         ]

#     def validate_received_quantity(self, value):
#         if value < 1:
#             raise serializers.ValidationError("Quantity must be at least 1.")
#         return value

#     def validate_unit_price(self, value):
#         if value is None or value < 0:
#             raise serializers.ValidationError("Unit price must be zero or greater.")
#         return value

#     def validate(self, attrs):
#         purchase_date = attrs.get("purchase_date")
#         expiry_date = attrs.get("expiry_date")

#         if purchase_date and expiry_date and expiry_date < purchase_date:
#             raise serializers.ValidationError({
#                 "expiry_date": ["Expiry date cannot be earlier than purchase date."]
#             })

#         return attrs

class ProductBatchCreateSerializer(serializers.Serializer):

    quantity = serializers.IntegerField(
        min_value=1,
        required=True
    )

    price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        required=True
    )

    purchase_date = serializers.DateField(
        required=True
    )

    expiry_date = serializers.DateField(
        required=True
    )

    def validate(self, attrs):
        purchase_date = attrs.get("purchase_date")
        expiry_date = attrs.get("expiry_date")

        if expiry_date < purchase_date:
            raise serializers.ValidationError({
                "expiry_date": "Expiry date cannot be earlier than purchase date."
            })

        return attrs


class ProductBatchByBarcodeSerializer(serializers.ModelSerializer):
    total_unit_labels = serializers.SerializerMethodField()

    class Meta:
        model = ProductBatch
        fields = [
            "id",
            "batch_code",
            "received_quantity",
            "available_quantity",
            "purchase_date",
            "expiry_date",
            "status",
            "unit_price",
            "created_at",
            "updated_at",
            "total_unit_labels",
        ]

    def get_total_unit_labels(self, obj):
        try:
            return obj.unit_labels.count()
        except Exception:
            logger.exception("Failed to count unit labels for batch_id=%s", obj.id)
            return 0


class ProductBatchListByBarcodeResponseSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    products_status = serializers.CharField(read_only=True)
    batches = ProductBatchByBarcodeSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "barcode",
            "category",
            "category_name",
            "status",
            "products_status",
            "price",
            "track_open_expiry_days",
            "open_expiry_days",
            "batches",
            "created_at",
            "updated_at",
        ]


class ProductSellBatchSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductBatch
        fields = [
            "id",
            "batch_code",
            "available_quantity",
            "received_quantity",
            "purchase_date",
            "expiry_date",
            "unit_price",
            "status",
        ]


class ProductScanSellResponseSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    batches = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "barcode",
            "price",
            "category",
            "category_name",
            "status",
            "products_status",
            "batches",
        ]

    def get_batches(self, obj):
        batches = obj.batches.filter(
            status__in=["available", "opened"],
            available_quantity__gt=0,
        ).order_by("expiry_date", "created_at")
        return ProductSellBatchSerializer(batches, many=True).data



class ScanSellProductSerializer(serializers.Serializer):
    # barcode = serializers.CharField(required=True)
    quantity = serializers.IntegerField(required=True, min_value=1)
    batch_id = serializers.UUIDField(required=False, allow_null=True)

    def validate_barcode(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Barcode is required.")
        return value





# open serializers
from rest_framework import serializers
from .models import Product, ProductBatch, ProductUnitLabel, BatchStatusChoices, ProductUnitStatusChoices


class ProductOpenBatchOptionSerializer(serializers.ModelSerializer):
    available_units = serializers.SerializerMethodField()

    class Meta:
        model = ProductBatch
        fields = [
            "id",
            "batch_code",
            "received_quantity",
            "available_quantity",
            "purchase_date",
            "expiry_date",
            "status",
            "unit_price",
            "available_units",
        ]

    def get_available_units(self, obj):
        return obj.unit_labels.filter(
            status=ProductUnitStatusChoices.AVAILABLE
        ).count()


class ProductScanOpenResponseSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    batches = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "barcode",
            "price",
            "category",
            "category_name",
            "status",
            "products_status",
            "track_open_expiry_days",
            "open_expiry_days",
            "batches",
        ]

    def get_batches(self, obj):
        batches = obj.batches.filter(
            status__in=[BatchStatusChoices.AVAILABLE, BatchStatusChoices.OPENED],
            available_quantity__gt=0,
        ).order_by("expiry_date", "created_at")
        return ProductOpenBatchOptionSerializer(batches, many=True).data



class ScanOpenSerializer(serializers.Serializer):
    unique_barcode = serializers.CharField(required=True)
    proof_image = serializers.ImageField(required=False, allow_null=True)

    def validate_unique_barcode(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Unique barcode is required.")
        return value




class OpenedUnitSerializer(serializers.ModelSerializer):
    batch_code = serializers.CharField(source="batch.batch_code", read_only=True)

    class Meta:
        model = ProductUnitLabel
        fields = [
            "id",
            "unit_number",
            "unique_barcode",
            "status",
            "opened_at",
            "opened_expiry_date",
            "batch",
            "batch_code",
        ]


class OpenedBatchSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductBatch
        fields = [
            "id",
            "batch_code",
            "received_quantity",
            "available_quantity",
            "purchase_date",
            "expiry_date",
            "status",
            "unit_price",
        ]





from rest_framework import serializers

class OpenedUnitMiniSerializer(serializers.ModelSerializer):
    batch = serializers.UUIDField(source="batch.id", read_only=True)
    batch_code = serializers.CharField(source="batch.batch_code", read_only=True)
    proof_image = serializers.SerializerMethodField()

    class Meta:
        model = ProductUnitLabel
        fields = [
            "id",
            "unit_number",
            "unique_barcode",
            "status",
            "opened_at",
            "opened_expiry_date",
            "batch",
            "batch_code",
            "proof_image",
        ]

    def get_proof_image(self, obj):
        proof = obj.open_proofs.order_by("-created_at").first()
        if not proof or not proof.proof_image:
            return None

        try:
            return proof.proof_image.url
        except Exception:
            return str(proof.proof_image)


from rest_framework import serializers


class OpenedProductListSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    category_image = serializers.SerializerMethodField()
    active_expiry_date = serializers.DateField(read_only=True)
    products_status = serializers.CharField(read_only=True)

    proof_image = serializers.SerializerMethodField()
    opened_unit = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "category",
            "category_name",
            "category_image",
            "name",
            "barcode",
            "quantity",
            "purchase_date",
            "expiry_date",
            "track_open_expiry_days",
            "open_expiry_days",
            "status",
            "products_status",
            "active_expiry_date",
            "price",
            "proof_image",
            "opened_unit",
            "created_at",
            "updated_at",
        ]

    def get_category_image(self, obj):
        try:
            return obj.category.image.url if obj.category and obj.category.image else None
        except Exception:
            return None

    def _get_filtered_units(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        status_param = request.query_params.get("status")

        allowed_statuses = [
            ProductUnitStatusChoices.OPENED,
            ProductUnitStatusChoices.SOLD,
            ProductUnitStatusChoices.REMOVED,
            ProductUnitStatusChoices.EXPIRED,
        ]

        units = (
            obj.unit_labels
            .select_related("batch")
            .prefetch_related("open_proofs")
        )

        if status_param in allowed_statuses:
            units = units.filter(status=status_param)
        else:
            units = units.filter(status=ProductUnitStatusChoices.OPENED)

        if user and getattr(user, "role", None) == "staff":
            units = units.filter(open_proofs__opened_by=user).distinct()

        return units.order_by("-opened_at", "-created_at")

    def get_opened_unit(self, obj):
        unit = self._get_filtered_units(obj).first()

        if not unit:
            return None

        return {
            "id": str(unit.id),
            "unit_number": unit.unit_number,
            "unique_barcode": unit.unique_barcode,
            "status": unit.status,
            "opened_at": unit.opened_at,
            "opened_expiry_date": unit.opened_expiry_date,
            "batch": str(unit.batch.id) if unit.batch else None,
            "batch_code": unit.batch.batch_code if unit.batch else None,
        }

    def get_proof_image(self, obj):
        unit = self._get_filtered_units(obj).first()

        if not unit:
            return None

        proof = unit.open_proofs.order_by("-created_at").first()
        if not proof or not proof.proof_image:
            return None

        try:
            return proof.proof_image.url
        except Exception:
            return str(proof.proof_image)

class OpenedProductDetailSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    category_image = serializers.SerializerMethodField()
    active_expiry_date = serializers.DateField(read_only=True)
    products_status = serializers.CharField(read_only=True)
    opened_units = serializers.SerializerMethodField()
    batches = OpenedBatchSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "category",
            "category_name",
            "category_image",
            "name",
            "barcode",
            "quantity",
            "purchase_date",
            "expiry_date",
            "track_open_expiry_days",
            "open_expiry_days",
            "status",
            "products_status",
            "active_expiry_date",
            "price",
            "description",
            "batches",
            "opened_units",
            "created_at",
            "updated_at",
        ]

    def get_category_image(self, obj):
        try:
            return obj.category.image.url if obj.category and obj.category.image else None
        except Exception:
            return None

    def get_opened_units(self, obj):
        units = obj.unit_labels.filter(status="opened").select_related("batch")
        return OpenedUnitSerializer(units, many=True).data






# # class ProductOpenProofSerializer(serializers.ModelSerializer):
# #     proof_image = serializers.SerializerMethodField()
# #     opened_by_name = serializers.CharField(source="opened_by.name", read_only=True)
# #     product_name = serializers.CharField(source="product.name", read_only=True)
# #     category_name = serializers.CharField(source="product.category.name", read_only=True)
# #     product_status = serializers.CharField(source="product.status", read_only=True)
# #     expiry_date = serializers.SerializerMethodField()
# #     days_left = serializers.SerializerMethodField()
# #     item_status = serializers.SerializerMethodField()

# #     class Meta:
# #         model = ProductOpenProof
# #         fields = [
# #             "id",
# #             "unit",
# #             "product",
# #             "product_name",
# #             "category_name",
# #             "opened_by",
# #             "opened_by_name",
# #             "proof_image",
# #             "product_status",
# #             "item_status",
# #             "expiry_date",
# #             "days_left",
# #             "scanned_barcode",
# #             "opened_at",
# #             "created_at",
# #         ]
# #         read_only_fields = fields

# #     def get_proof_image(self, obj):
# #         try:
# #             if not obj.proof_image:
# #                 return None
# #             if hasattr(obj.proof_image, "url"):
# #                 return obj.proof_image.url
# #             return str(obj.proof_image)
# #         except Exception:
# #             return None

# #     def _get_effective_expiry_date(self, obj):
# #         if getattr(obj, "unit", None) and getattr(obj.unit, "opened_expiry_date", None):
# #             return obj.unit.opened_expiry_date

# #         if getattr(obj, "batch", None) and getattr(obj.batch, "expiry_date", None):
# #             return obj.batch.expiry_date

# #         if getattr(obj, "product", None) and getattr(obj.product, "expiry_date", None):
# #             return obj.product.expiry_date

# #         return None

# #     def get_expiry_date(self, obj):
# #         expiry_date = self._get_effective_expiry_date(obj)
# #         return expiry_date.isoformat() if expiry_date else None

# #     def get_days_left(self, obj):
# #         expiry_date = self._get_effective_expiry_date(obj)
# #         if not expiry_date:
# #             return None

# #         today = timezone.localdate()
# #         return (expiry_date - today).days

# #     def get_item_status(self, obj):
# #         annotated_status = getattr(obj, "item_status", None)
# #         if annotated_status:
# #             return annotated_status

# #         days_left = self.get_days_left(obj)

# #         if getattr(obj.product, "is_deleted", False) or getattr(obj.product, "status", None) == "removed":
# #             return "remove_item"

# #         if days_left is None:
# #             return "open_item"
# #         if days_left < 0:
# #             return "remove_item"
# #         if days_left <= 1:
# #             return "urgent"
# #         if days_left <= 3:
# #             return "expiring_soon"
# #         return "open_item"
# from django.utils import timezone
# from rest_framework import serializers

class ProductOpenProofSerializer(serializers.ModelSerializer):
    proof_image = serializers.SerializerMethodField()
    opened_by_name = serializers.CharField(source="opened_by.name", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    category_name = serializers.CharField(source="product.category.name", read_only=True)
    product_status = serializers.CharField(source="product.status", read_only=True)
    expiry_date = serializers.SerializerMethodField()
    days_left = serializers.SerializerMethodField()
    item_status = serializers.SerializerMethodField()

    class Meta:
        model = ProductOpenProof
        fields = [
            "id",
            "unit",
            "product",
            "product_name",
            "category_name",
            "opened_by",
            "opened_by_name",
            "proof_image",
            "product_status",
            "item_status",
            "expiry_date",
            "days_left",
            "scanned_barcode",
            "opened_at",
            "created_at",
        ]
        read_only_fields = fields

    def get_proof_image(self, obj):
        try:
            if not obj.proof_image:
                return None
            if hasattr(obj.proof_image, "url"):
                return obj.proof_image.url
            return str(obj.proof_image)
        except Exception:
            return None

    def _get_effective_expiry_date(self, obj):
        # 1) opened unit expiry has highest priority
        if getattr(obj, "unit", None) and getattr(obj.unit, "opened_expiry_date", None):
            return obj.unit.opened_expiry_date

        # 2) fallback to unit's batch expiry
        if (
            getattr(obj, "unit", None)
            and getattr(obj.unit, "batch", None)
            and getattr(obj.unit.batch, "expiry_date", None)
        ):
            return obj.unit.batch.expiry_date

        # 3) fallback to product expiry
        if getattr(obj, "product", None) and getattr(obj.product, "expiry_date", None):
            return obj.product.expiry_date

        return None

    def get_expiry_date(self, obj):
        expiry_date = self._get_effective_expiry_date(obj)
        return expiry_date.isoformat() if expiry_date else None

    def get_days_left(self, obj):
        expiry_date = self._get_effective_expiry_date(obj)
        if not expiry_date:
            return None

        today = timezone.localdate()
        return (expiry_date - today).days

    def get_item_status(self, obj):
        annotated_status = getattr(obj, "item_status", None)
        if annotated_status:
            return annotated_status

        if getattr(obj.product, "is_deleted", False) or getattr(obj.product, "status", None) == "removed":
            return "remove_item"

        days_left = self.get_days_left(obj)

        if days_left is None:
            return "open_item"
        if days_left < 0:
            return "remove_item"
        if days_left <= 1:
            return "urgent"
        if days_left <= 3:
            return "expiring_soon"
        return "open_item"
     
class FoodSavingWeekdaySummarySerializer(serializers.Serializer):
    weekday = serializers.CharField()
    weekday_number = serializers.IntegerField()
    total_food_quantity = serializers.IntegerField()
    total_products = serializers.IntegerField()
    total_food_value = serializers.DecimalField(max_digits=14, decimal_places=2)




class BatchRemoveByQuantitySerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1)

    def validate_quantity(self, value):
        if value < 1:
            raise serializers.ValidationError("Quantity must be at least 1.")
        return value

