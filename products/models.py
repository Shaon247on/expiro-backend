from django.db import models
from django.utils.text import slugify
from cloudinary.models import CloudinaryField
from decimal import Decimal
from datetime import date, timedelta
from accounts.enums import RoleChoices
from django.db import models
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from datetime import date, timedelta
from decimal import Decimal
import uuid

from django.db import models
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.core.files.base import ContentFile

from django.conf import settings
from django.utils.text import slugify


class ProductCategory(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, blank=True)
    description = models.TextField(blank=True, null=True)

    image = CloudinaryField("image", blank=True, null=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="product_categories",
        null=True,        # ✅ TEMPORARY
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # class Meta:
    #     db_table = "product_categories"
    #     ordering = ["name"]
    #     unique_together = ("name", "created_by")  # ✅ important

    # def __str__(self):
    #     return self.name

    # def save(self, *args, **kwargs):
    #     if not self.slug:
    #         base_slug = slugify(self.name)
    #         slug = base_slug
    #         counter = 1

    #         while ProductCategory.objects.filter(
    #             slug=slug,
    #             created_by=self.created_by   #  per-admin slug uniqueness
    #         ).exclude(pk=self.pk).exists():
    #             slug = f"{base_slug}-{counter}"
    #             counter += 1

    #         self.slug = slug

    #     super().save(*args, **kwargs)
    class Meta:
        db_table = "product_categories"
        ordering = ["name"]

        # 🔥 IMPORTANT: enforce per-admin uniqueness
        constraints = [
            models.UniqueConstraint(
                fields=["name", "created_by"],
                name="unique_category_per_admin"
            )
        ]

    def save(self, *args, **kwargs):
        self.name = self.name.strip()

        if not self.slug:
            base_slug = slugify(self.name)
            slug = base_slug
            counter = 1

            while ProductCategory.objects.filter(
                slug=slug,
                created_by=self.created_by
            ).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1

            self.slug = slug

        super().save(*args, **kwargs)





# product model

from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.conf import settings


class ProductStatusChoices(models.TextChoices):
    ACTIVE = "active", "Active"
    OPENED = "opened", "Opened"
    REMOVED = "removed", "Removed"


    
class BatchStatusChoices(models.TextChoices):
    AVAILABLE = "available", "Available"
    OPENED = "opened", "Opened"
    SOLD_OUT = "sold_out", "Sold Out"
    REMOVED = "removed", "Removed"
    EXPIRED = "expired", "Expired"


class ProductUnitStatusChoices(models.TextChoices):
    AVAILABLE = "available", "Available"
    OPENED = "opened", "Opened"
    SOLD = "sold", "Sold"
    REMOVED = "removed", "Removed"
    EXPIRED = "expired", "Expired"


class Product(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )
    category = models.ForeignKey(
        "ProductCategory",
        on_delete=models.PROTECT,
        related_name="products",
    )
    name = models.CharField(max_length=150, db_index=True)
    # barcode = models.CharField(max_length=100, unique=True, null=True, blank=True, db_index=True)
    barcode = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        unique=True,
        db_index=True
    )

    quantity = models.PositiveIntegerField(default=0)
    # total_quantity = models.PositiveIntegerField(default=0)  # ALL CREATED
    purchase_date = models.DateField()
    expiry_date = models.DateField()

    track_open_expiry_days = models.BooleanField(default=False)
    open_expiry_days = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
    )
    labels_print_confirmed = models.BooleanField(default=False)

    status = models.CharField(
        max_length=20,
        choices=ProductStatusChoices.choices,
        default=ProductStatusChoices.ACTIVE,
        db_index=True,
    )
    price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    description = models.TextField(blank=True, null=True)

    is_deleted = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_products"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "products"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["name"]),
            models.Index(fields=["barcode"]),
            models.Index(fields=["status"]),
            models.Index(fields=["expiry_date"]),
            models.Index(fields=["created_at"]),
        ]

    def clean(self):
        errors = {}

        if self.purchase_date and self.expiry_date and self.expiry_date < self.purchase_date:
            errors["expiry_date"] = "Expiry cannot be earlier than purchase date."

        if self.track_open_expiry_days and not self.open_expiry_days:
            errors["open_expiry_days"] = "Required when tracking is enabled."

        if self.track_open_expiry_days and not self.labels_print_confirmed:
            errors["labels_print_confirmed"] = "Barcode labels must be confirmed before saving."

        if not self.track_open_expiry_days:
            self.open_expiry_days = None

        if errors:
            raise ValidationError(errors)

    @property
    def active_expiry_date(self):
        opened_unit = self.unit_labels.filter(
            status=ProductUnitStatusChoices.OPENED,
            opened_expiry_date__isnull=False,
        ).order_by("opened_expiry_date").first()
        if opened_unit:
            return opened_unit.opened_expiry_date
        return self.expiry_date

    @property
    def products_status(self):
        today = timezone.now().date()
        active_expiry = self.active_expiry_date

        if self.status == ProductStatusChoices.REMOVED or self.is_deleted:
            return "remove_item"

        if self.unit_labels.filter(status=ProductUnitStatusChoices.OPENED).exists():
            if active_expiry < today:
                return "remove_item"
            return "open_item"

        if active_expiry < today:
            return "remove_item"

        days_left = (active_expiry - today).days
        if days_left <= 1:
            return "urgent"
        if days_left <= 3:
            return "expiring_soon"
        return "safe_item"
        
    @property
    def profit_per_product(self):
        total_profit = 0

        for batch in self.batches.all():
            sold_units = batch.unit_labels.filter(
                status=ProductUnitStatusChoices.SOLD
            ).count()

            total_profit += sold_units * (self.price - batch.unit_price)

        return total_profit

    def __str__(self):
        return self.name


class ProductBatch(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="batches")
    batch_code = models.CharField(max_length=50, unique=True, db_index=True)

    received_quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    available_quantity = models.PositiveIntegerField(validators=[MinValueValidator(0)])

    purchase_date = models.DateField()
    expiry_date = models.DateField()

    status = models.CharField(
        max_length=20,
        choices=BatchStatusChoices.choices,
        default=BatchStatusChoices.AVAILABLE,
        db_index=True,
    )
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "product_batches"
        ordering = ["expiry_date", "created_at"]
        indexes = [
            models.Index(fields=["product"]),
            models.Index(fields=["batch_code"]),
            models.Index(fields=["expiry_date"]),
            models.Index(fields=["status"]),
            models.Index(fields=["created_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(available_quantity__gte=0),
                name="batch_available_quantity_gte_0",
            ),
            models.CheckConstraint(
                condition=Q(available_quantity__lte=F("received_quantity")),
                name="batch_available_quantity_lte_received_quantity",
            ),
        ]

    def clean(self):
        errors = {}

        if self.available_quantity > self.received_quantity:
            errors["available_quantity"] = "Available quantity cannot be greater than received quantity."

        if self.purchase_date and self.expiry_date and self.expiry_date < self.purchase_date:
            errors["expiry_date"] = "Expiry date cannot be earlier than purchase date."

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not self.batch_code:
            self.batch_code = f"BATCH-{uuid.uuid4().hex[:10].upper()}"

        if self.available_quantity == 0:
            self.status = BatchStatusChoices.SOLD_OUT

        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def cost_price(self):
        return self.unit_price

    @property
    def selling_price(self):
        return self.product.price

    @property
    def profit_per_unit(self):
        return self.product.price - self.unit_price

    def __str__(self):
        return f"{self.product.name} - {self.batch_code}"


class ProductUnitLabel(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="unit_labels")
    batch = models.ForeignKey(ProductBatch, on_delete=models.CASCADE, related_name="unit_labels", null=True,blank=True)

    unit_number = models.PositiveIntegerField()
    unique_barcode = models.CharField(max_length=120, unique=True, db_index=True)
    sold_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sold_product_units"
    )

    status = models.CharField(
        max_length=20,
        choices=ProductUnitStatusChoices.choices,
        default=ProductUnitStatusChoices.AVAILABLE,
        db_index=True,
    )

    opened_at = models.DateField(null=True, blank=True)
    opened_expiry_date = models.DateField(null=True, blank=True)

    sold_at = models.DateTimeField(null=True, blank=True)
    removed_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "product_unit_labels"
        unique_together = (("product", "batch", "unit_number"),)
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["unique_barcode"]),
            models.Index(fields=["opened_expiry_date"]),
        ]

    def clean(self):
        errors = {}

        if not self.product_id:
            errors["product"] = "Product is required."

        if not self.batch_id:
            errors["batch"] = "Batch is required."

        if self.product_id and self.batch_id:
            try:
                if self.batch.product_id != self.product_id:
                    errors["batch"] = "Batch does not belong to product."
            except ProductBatch.DoesNotExist:
                errors["batch"] = "Batch does not exist."

        if self.status == ProductUnitStatusChoices.SOLD and not self.sold_at:
            errors["sold_at"] = "Sold time required."

        if self.status == ProductUnitStatusChoices.REMOVED and not self.removed_at:
            errors["removed_at"] = "Removed time required."

        if errors:
            raise ValidationError(errors)
    
    @property
    def profit_per_batch(self):
        sold_units = self.unit_labels.filter(
            status=ProductUnitStatusChoices.SOLD
        ).count()

        return sold_units * (self.product.price - self.unit_price)

    def save(self, *args, **kwargs):
        if not self.unique_barcode:
            for _ in range(5):
                code = f"UNIT-{uuid.uuid4().hex[:12].upper()}"
                if not ProductUnitLabel.objects.filter(unique_barcode=code).exists():
                    self.unique_barcode = code
                    break
            else:
                raise ValidationError("Could not generate unique barcode.")

        if (
            self.status == ProductUnitStatusChoices.OPENED
            and self.opened_at
            and self.product.track_open_expiry_days
            and self.product.open_expiry_days
        ):
            self.opened_expiry_date = self.opened_at + timedelta(days=self.product.open_expiry_days)

        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.unique_barcode



# proof model
from cloudinary.models import CloudinaryField
from django.conf import settings

class ProductOpenProof(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )
    unit = models.ForeignKey(
        "ProductUnitLabel",
        on_delete=models.CASCADE,
        related_name="open_proofs"
    )
    product = models.ForeignKey(
        "Product",
        on_delete=models.CASCADE,
        related_name="open_proofs"
    )

    opened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="opened_product_proofs"
    )

    proof_image = CloudinaryField("image", blank=True, null=True)

    scanned_barcode = models.CharField(max_length=120)
    opened_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "product_open_proofs"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["opened_at"]),
            models.Index(fields=["scanned_barcode"]),
        ]

    def __str__(self):
        return f"Open Proof - {self.scanned_barcode}"