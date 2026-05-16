from django.db import models
import uuid
# Create your models here.
from django.db import models
from products.models import Product
# from datetime import datetime

from django.conf import settings

class NotificationTypeChoices(models.TextChoices):
    URGENT = "urgent", "Urgent"
    EXPIRING_SOON = "expiring_soon", "Expiring Soon"
    LOW_STOCK = "low_stock", "Low Stock"
    OPEN_ITEM = "open_item", "Open Item"
    EXPIRED = "expired", "Expired"


class InventorySnapshot(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )
    snapshot_date = models.DateField(unique=True)

    total_active_products = models.PositiveIntegerField(default=0)
    expiring_soon_products = models.PositiveIntegerField(default=0)
    low_stock_products = models.PositiveIntegerField(default=0)
    open_products = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "inventory_snapshots"
        ordering = ["-snapshot_date"]

    def __str__(self):
        return f"Snapshot {self.snapshot_date}"



class ProductNotification(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="product_notifications",
        null=True,
        blank=True,
    )

    batch = models.ForeignKey(
        "products.ProductBatch",
        on_delete=models.CASCADE,
        related_name="product_notifications",
        null=True,
        blank=True,
    )

    #  IMPORTANT
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
        null=True,
        blank=True,
    )

    notification_type = models.CharField(
        max_length=30,
        choices=NotificationTypeChoices.choices,
        db_index=True,
    )

    title = models.CharField(max_length=255)
    message = models.TextField()

    alert_key = models.CharField(
        max_length=255,
        unique=True,
        db_index=True
    )

    is_read = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "product_notifications"
        ordering = ["-created_at"]

    def __str__(self):
        return self.title