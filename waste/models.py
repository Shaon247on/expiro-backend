from django.db import models

# Create your models here.
from django.db import models
from products.models import Product


class WasteRecord(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="waste_records"
    )
    quantity = models.PositiveIntegerField()
    reason = models.CharField(max_length=100)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "waste_records"
        ordering = ["-recorded_at"]