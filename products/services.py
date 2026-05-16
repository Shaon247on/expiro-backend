



import uuid
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.db.models import Count, F, ExpressionWrapper, DecimalField, Sum, Q
from .models import ProductBatch, ProductUnitStatusChoices
from django.utils import timezone
from itertools import chain
from django.db import models, transaction
from products.models import ProductBatch, ProductUnitLabel, ProductUnitStatusChoices
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from products.models import (
    Product,
    ProductBatch,
    ProductUnitLabel,
    ProductStatusChoices,
    ProductUnitStatusChoices,
    BatchStatusChoices,
    ProductOpenProof,
)

def generate_unique_unit_barcode() -> str:
    return f"UNIT-{uuid.uuid4().hex[:12].upper()}"


from django.db.models import Count


# def _update_product_status(product: Product) -> None:
#     counts = product.unit_labels.values("status").annotate(total=Count("id"))
#     status_map = {item["status"]: item["total"] for item in counts}

#     available_count = status_map.get(ProductUnitStatusChoices.AVAILABLE, 0)
#     opened_count = status_map.get(ProductUnitStatusChoices.OPENED, 0)
#     sold_count = status_map.get(ProductUnitStatusChoices.SOLD, 0)
#     removed_count = status_map.get(ProductUnitStatusChoices.REMOVED, 0)
#     expired_count = status_map.get(ProductUnitStatusChoices.EXPIRED, 0)

#     total_count = available_count + opened_count + sold_count + removed_count + expired_count

#     if product.is_deleted:
#         new_status = ProductStatusChoices.REMOVED
#     elif opened_count > 0:
#         new_status = ProductStatusChoices.OPENED
#     elif available_count > 0:
#         new_status = ProductStatusChoices.ACTIVE
#     elif removed_count == total_count and total_count > 0:
#         new_status = ProductStatusChoices.REMOVED
#     else:
#         new_status = ProductStatusChoices.ACTIVE

#     if product.status != new_status:
#         product.status = new_status
#         product.save(update_fields=["status", "updated_at"])

# =========================================================
# STATUS UPDATERS
# =========================================================

def _update_product_status(product: Product):
    counts = product.unit_labels.values("status").annotate(total=Count("id"))
    status_map = {i["status"]: i["total"] for i in counts}

    available = status_map.get(ProductUnitStatusChoices.AVAILABLE, 0)
    opened = status_map.get(ProductUnitStatusChoices.OPENED, 0)
    removed = status_map.get(ProductUnitStatusChoices.REMOVED, 0)
    expired = status_map.get(ProductUnitStatusChoices.EXPIRED, 0)

    total = available + opened + removed + expired

    if product.is_deleted:
        new_status = ProductStatusChoices.REMOVED
    elif opened > 0:
        new_status = ProductStatusChoices.OPENED
    elif available > 0:
        new_status = ProductStatusChoices.ACTIVE
    elif total == 0:
        new_status = ProductStatusChoices.REMOVED
    else:
        new_status = ProductStatusChoices.ACTIVE

    if product.status != new_status:
        Product.objects.filter(pk=product.pk).update(
            status=new_status
        )

# def _update_batch_status(batch):
#     qs = batch.unit_labels.values("status").annotate(total=Count("id"))
#     status_map = {i["status"]: i["total"] for i in qs}

#     available = status_map.get(ProductUnitStatusChoices.AVAILABLE, 0)
#     opened = status_map.get(ProductUnitStatusChoices.OPENED, 0)
#     sold = status_map.get(ProductUnitStatusChoices.SOLD, 0)
#     removed = status_map.get(ProductUnitStatusChoices.REMOVED, 0)
#     expired = status_map.get(ProductUnitStatusChoices.EXPIRED, 0)

#     total = available + opened + sold + removed + expired

#     if total == 0:
#         new_status = BatchStatusChoices.SOLD_OUT
#     elif removed == total:
#         new_status = BatchStatusChoices.REMOVED
#     elif expired == total:
#         new_status = BatchStatusChoices.EXPIRED
#     elif available > 0:
#         new_status = BatchStatusChoices.AVAILABLE
#     elif opened > 0:
#         new_status = BatchStatusChoices.OPENED
#     else:
#         new_status = BatchStatusChoices.SOLD_OUT

#     if batch.status != new_status:
#         batch.status = new_status
#         batch.save(update_fields=["status"])


def _update_batch_status(batch: ProductBatch):
    qs = batch.unit_labels.values("status").annotate(total=Count("id"))
    status_map = {i["status"]: i["total"] for i in qs}

    available = status_map.get(ProductUnitStatusChoices.AVAILABLE, 0)
    opened = status_map.get(ProductUnitStatusChoices.OPENED, 0)
    sold = status_map.get(ProductUnitStatusChoices.SOLD, 0)
    removed = status_map.get(ProductUnitStatusChoices.REMOVED, 0)
    expired = status_map.get(ProductUnitStatusChoices.EXPIRED, 0)

    total = available + opened + sold + removed + expired

    if total == 0:
        new_status = BatchStatusChoices.SOLD_OUT
    elif removed == total:
        new_status = BatchStatusChoices.REMOVED
    elif expired == total:
        new_status = BatchStatusChoices.EXPIRED
    elif available > 0:
        new_status = BatchStatusChoices.AVAILABLE
    elif opened > 0:
        new_status = BatchStatusChoices.OPENED
    else:
        new_status = BatchStatusChoices.SOLD_OUT

    if batch.status != new_status:
        ProductBatch.objects.filter(pk=batch.pk).update(status=new_status)



@transaction.atomic
def generate_batch_and_labels(product: Product) -> ProductBatch:
    if product.quantity < 1:
        raise ValidationError("Product quantity must be at least 1.")

    batch = ProductBatch.objects.create(
        product=product,
        received_quantity=product.quantity,
        available_quantity=product.quantity,
        purchase_date=product.purchase_date,
        expiry_date=product.expiry_date,
        unit_price=product.price,
    )

    labels = []
    used_codes = set()

    for unit_number in range(1, product.quantity + 1):
        for _ in range(20):
            code = generate_unique_unit_barcode()

            if code in used_codes:
                continue

            if ProductUnitLabel.objects.filter(unique_barcode=code).exists():
                continue

            used_codes.add(code)

            labels.append(
                ProductUnitLabel(
                    product=product,
                    batch=batch,
                    unit_number=unit_number,
                    unique_barcode=code,
                )
            )
            break

    ProductUnitLabel.objects.bulk_create(labels)

    #  IMPORTANT FIX: sync everything AFTER label creation
    sync_everything(product=product, batch=batch)

    batch.refresh_from_db()
    product.refresh_from_db()

    return batch



# batch
@transaction.atomic
def _open_unit(
    unit: ProductUnitLabel,
    *,
    scanned_barcode: str,
    user=None,
    proof_image=None,
    create_proof=False,
):
    """
    Shared helper:
    - validates unit/batch/product
    - opens one exact unit
    - decreases batch available_quantity by 1
    - updates batch/product status
    - optionally creates proof
    """
    if not unit.product_id:
        raise ValidationError({"unique_barcode": ["Product not found for this unit."]})

    if not unit.batch_id:
        raise ValidationError({"unique_barcode": ["Batch not found for this unit."]})

    product = unit.product
    batch = ProductBatch.objects.select_for_update().get(id=unit.batch_id)
    today = timezone.now().date()

    if product.is_deleted:
        raise ValidationError({"unique_barcode": ["This product is deleted."]})

    if unit.status == ProductUnitStatusChoices.OPENED:
        raise ValidationError({"unique_barcode": ["This product unit is already opened."]})

    if unit.status in [
        ProductUnitStatusChoices.SOLD,
        ProductUnitStatusChoices.REMOVED,
        ProductUnitStatusChoices.EXPIRED,
    ]:
        raise ValidationError({"unique_barcode": [f"This unit is {unit.status} and cannot be opened."]})

    if unit.status != ProductUnitStatusChoices.AVAILABLE:
        raise ValidationError({"unique_barcode": ["Only available units can be opened."]})

    if batch.status not in [BatchStatusChoices.AVAILABLE, BatchStatusChoices.OPENED]:
        raise ValidationError({"unique_barcode": ["This batch is not openable."]})

    if batch.available_quantity <= 0:
        raise ValidationError({"unique_barcode": ["No available quantity left in this batch."]})

    if batch.expiry_date and batch.expiry_date < today:
        raise ValidationError({"unique_barcode": ["This batch is already expired."]})

    unit.status = ProductUnitStatusChoices.OPENED
    unit.opened_at = today

    if product.track_open_expiry_days and product.open_expiry_days:
        unit.opened_expiry_date = today + timedelta(days=product.open_expiry_days)
    else:
        unit.opened_expiry_date = None

    unit.save(update_fields=["status", "opened_at", "opened_expiry_date"])

    sync_everything(product=product, batch=batch)

    batch.refresh_from_db()
    product.refresh_from_db()

    proof = None
    if create_proof:
        proof = ProductOpenProof.objects.create(
            unit=unit,
            product=product,
            opened_by=user if user and getattr(user, "is_authenticated", False) else None,
            proof_image=proof_image,
            scanned_barcode=scanned_barcode,
            opened_at=timezone.now(),
        )

    return unit, proof



# @transaction.atomic
# def create_unit_labels_for_batch(product, batch, quantity):
#     if quantity < 1:
#         return []

#     existing_count = ProductUnitLabel.objects.filter(product=product).count()
#     labels = []

#     for i in range(1, quantity + 1):
#         labels.append(
#             ProductUnitLabel(
#                 product=product,
#                 batch=batch,
#                 unit_number=existing_count + i,
#                 unique_barcode=generate_unique_unit_barcode(),
#                 status=ProductUnitStatusChoices.AVAILABLE,
#             )
#         )

#     ProductUnitLabel.objects.bulk_create(labels)
#     return labels

@transaction.atomic
def create_unit_labels_for_batch(product, batch, quantity):
    if quantity < 1:
        return []

    existing_count = ProductUnitLabel.objects.filter(product=product).count()
    labels = []

    for i in range(1, quantity + 1):
        labels.append(
            ProductUnitLabel(
                product=product,
                batch=batch,
                unit_number=existing_count + i,
                unique_barcode=generate_unique_unit_barcode(),
                status=ProductUnitStatusChoices.AVAILABLE,
            )
        )

    ProductUnitLabel.objects.bulk_create(labels)

    #  IMPORTANT FIX
    sync_everything(product=product, batch=batch)

    return labels


@transaction.atomic
def open_unit_by_barcode(barcode: str) -> ProductUnitLabel:
    barcode = (barcode or "").strip()
    if not barcode:
        raise ValidationError({"unique_barcode": ["Unique barcode is required."]})

    try:
        unit = (
            ProductUnitLabel.objects
            .select_for_update()
            .select_related("product")
            .get(
                unique_barcode__iexact=barcode,
                product__is_deleted=False,
            )
        )
    except ProductUnitLabel.DoesNotExist:
        raise ValidationError({"unique_barcode": ["No product unit found for this barcode."]})

    unit, _ = _open_unit(
        unit,
        scanned_barcode=barcode,
        create_proof=False,
    )
    return unit


@transaction.atomic
def open_unit_by_barcode_with_proof(*, barcode: str, user=None, proof_image=None):
    barcode = (barcode or "").strip()
    if not barcode:
        raise ValidationError({"unique_barcode": ["Unique barcode is required."]})

    try:
        unit = (
            ProductUnitLabel.objects
            .select_for_update()
            .select_related("product")
            .get(
                unique_barcode__iexact=barcode,
                product__is_deleted=False,
            )
        )
    except ProductUnitLabel.DoesNotExist:
        raise ValidationError({"unique_barcode": ["No product unit found for this barcode."]})

    return _open_unit(
        unit,
        scanned_barcode=barcode,
        user=user,
        proof_image=proof_image,
        create_proof=True,
    )
    

@transaction.atomic
def open_product_by_barcode_and_batch_with_proof(*, barcode: str, batch_id, user=None, proof_image=None, note=None):
    print("SERVICE START", barcode, batch_id)

    barcode = (barcode or "").strip()
    if not barcode:
        raise ValidationError({"barcode": ["Barcode is required."]})

    today = timezone.now().date()

    try:
        product = Product.objects.select_for_update().get(
            barcode__iexact=barcode,
            is_deleted=False,
        )
        print("PRODUCT FOUND", product.id, product.name)
    except Product.DoesNotExist:
        raise ValidationError({"barcode": ["No product found for this barcode."]})

    try:
        batch = (
            ProductBatch.objects
            .select_for_update()
            .select_related("product")
            .get(id=batch_id, product=product)
        )
        print("BATCH FOUND", batch.id, batch.batch_code)
    except ProductBatch.DoesNotExist:
        raise ValidationError({"batch_id": ["Selected batch was not found for this product."]})

    if batch.status not in [BatchStatusChoices.AVAILABLE, BatchStatusChoices.OPENED]:
        raise ValidationError({"batch_id": ["This batch is not openable."]})

    if batch.available_quantity <= 0:
        raise ValidationError({"batch_id": ["No available quantity left in this batch."]})

    if batch.expiry_date and batch.expiry_date < today:
        raise ValidationError({"batch_id": ["This batch is already expired."]})

    unit = (
        ProductUnitLabel.objects
        .select_for_update()
        .select_related("product", "batch")
        .filter(
            product=product,
            batch=batch,
            status=ProductUnitStatusChoices.AVAILABLE,
        )
        .order_by("unit_number")
        .first()
    )

    print("UNIT FOUND", unit.id if unit else None)

    if not unit:
        raise ValidationError({"batch_id": ["No available unit found in this batch."]})

    opened_unit, proof = _open_unit(
        unit,
        scanned_barcode=barcode,
        user=user,
        proof_image=proof_image,
        note=note,
        create_proof=True,
    )

    print("UNIT OPENED", opened_unit.id)
    print("PROOF CREATED", proof.id if proof else None)

    batch.refresh_from_db()
    product.refresh_from_db()

    return {
        "product": product,
        "batch": batch,
        "unit": opened_unit,
        "proof": proof,
    }


@transaction.atomic
def mark_unit_sold(unit: ProductUnitLabel, user=None) -> ProductUnitLabel:
    try:
        unit = ProductUnitLabel.objects.select_for_update().get(pk=unit.pk)
    except ProductUnitLabel.DoesNotExist:
        raise ValidationError("Product unit not found.")

    if not unit.batch_id:
        raise ValidationError("Product unit has no batch assigned.")

    if not unit.product_id:
        raise ValidationError("Product unit has no product assigned.")

    try:
        batch = ProductBatch.objects.select_for_update().get(id=unit.batch_id)
    except ProductBatch.DoesNotExist:
        raise ValidationError("Batch not found for this product unit.")

    if batch.available_quantity <= 0:
        raise ValidationError("No stock available in this batch.")

    if unit.status in [
        ProductUnitStatusChoices.SOLD,
        ProductUnitStatusChoices.REMOVED,
        ProductUnitStatusChoices.EXPIRED,
    ]:
        raise ValidationError("This unit cannot be sold in its current state.")

    unit.status = ProductUnitStatusChoices.SOLD
    unit.sold_at = timezone.now()
    unit.sold_by = user if user and getattr(user, "is_authenticated", False) else None
    unit.save(update_fields=["status", "sold_at", "sold_by"])

    sync_everything(product=unit.product, batch=batch)
    batch.refresh_from_db()
    unit.product.refresh_from_db()

    return unit





@transaction.atomic
def mark_unit_removed(unit):
    unit = ProductUnitLabel.objects.select_for_update().select_related("product", "batch").get(pk=unit.pk)

    if unit.status == ProductUnitStatusChoices.REMOVED:
        raise ValidationError("Already removed")

    if unit.status == ProductUnitStatusChoices.SOLD:
        raise ValidationError("Sold cannot be removed")

    unit.status = ProductUnitStatusChoices.REMOVED
    unit.removed_at = timezone.now()
    unit.save(update_fields=["status", "removed_at"])

    batch = unit.batch


    sync_everything(product=unit.product, batch=batch)

    batch.refresh_from_db()
    unit.product.refresh_from_db()

    return unit


def get_product_unit_status_counts(product):
    qs = product.unit_labels.values("status").annotate(total=Count("id"))
    status_map = {i["status"]: i["total"] for i in qs}

    return {
        "available_units_count": status_map.get(ProductUnitStatusChoices.AVAILABLE, 0),
        "opened_units_count": status_map.get(ProductUnitStatusChoices.OPENED, 0),
        "sold_units_count": status_map.get(ProductUnitStatusChoices.SOLD, 0),
        "removed_units_count": status_map.get(ProductUnitStatusChoices.REMOVED, 0),
        "expired_units_count": status_map.get(ProductUnitStatusChoices.EXPIRED, 0),
    }


@transaction.atomic
def sell_product_by_barcode(*, barcode=None, quantity: int, batch_id=None, user=None):

    if quantity < 1:
        raise ValidationError({
            "quantity": ["Quantity must be at least 1."]
        })

    product = None

    batches_qs = (
        ProductBatch.objects
        .select_for_update()
        .select_related("product")
    )

    # =========================================================
    # CASE 1 -> SELL FROM SPECIFIC BATCH
    # =========================================================

    if batch_id:

        try:
            batch = batches_qs.get(
                id=batch_id,
                product__is_deleted=False,
            )

        except ProductBatch.DoesNotExist:
            raise ValidationError({
                "batch_id": ["No batch found for this id."]
            })

        product = batch.product

        if batch.status not in [
            BatchStatusChoices.AVAILABLE,
            BatchStatusChoices.OPENED,
        ]:
            raise ValidationError({
                "batch_id": ["This batch is not sellable."]
            })

        # REAL AVAILABLE COUNT
        real_available = ProductUnitLabel.objects.filter(
            product=product,
            batch=batch,
            status=ProductUnitStatusChoices.AVAILABLE,
        ).count()

        if real_available <= 0:
            raise ValidationError({
                "batch_id": ["No available quantity left in this batch."]
            })

        if quantity > real_available:
            raise ValidationError({
                "quantity": [
                    f"Requested quantity exceeds available stock in this batch. Available: {real_available}."
                ]
            })

        units = list(
            ProductUnitLabel.objects
            .select_for_update()
            .filter(
                product=product,
                batch=batch,
                status=ProductUnitStatusChoices.AVAILABLE,
            )
            .order_by("unit_number")[:quantity]
        )

        if len(units) < quantity:
            raise ValidationError({
                "quantity": [
                    "Sell failed because enough available unit labels were not found in this batch."
                ]
            })

        now = timezone.now()

        for unit in units:
            unit.status = ProductUnitStatusChoices.SOLD
            unit.sold_at = now
            unit.sold_by = (
                user if user and getattr(user, "is_authenticated", False)
                else None
            )

            unit.save(update_fields=[
                "status",
                "sold_at",
                "sold_by",
            ])

        # SYNC EVERYTHING
        sync_everything(product=product, batch=batch)

        batch.refresh_from_db()
        product.refresh_from_db()

        return {
            "product": product,
            "sold_quantity": len(units),
            "sold_units": units,
            "updated_batches": [batch],
        }

    # =========================================================
    # CASE 2 -> SELL BY PRODUCT BARCODE
    # =========================================================

    barcode = (barcode or "").strip()

    if not barcode:
        raise ValidationError({
            "barcode": [
                "Barcode is required when batch_id is not provided."
            ]
        })

    product = Product.objects.filter(
        barcode__iexact=barcode,
        is_deleted=False,
    ).first()

    if not product:
        raise ValidationError({
            "barcode": ["No product found for this barcode."]
        })

    batches = list(
        batches_qs.filter(
            product=product,
            status__in=[
                BatchStatusChoices.AVAILABLE,
                BatchStatusChoices.OPENED,
            ]
        ).order_by("expiry_date", "created_at")
    )

    if not batches:
        raise ValidationError({
            "batch_id": ["No available batch found for this product."]
        })

    # REAL TOTAL AVAILABLE
    total_available = ProductUnitLabel.objects.filter(
        product=product,
        status=ProductUnitStatusChoices.AVAILABLE,
    ).count()

    if quantity > total_available:
        raise ValidationError({
            "quantity": [
                f"Requested quantity exceeds available stock. Available: {total_available}."
            ]
        })

    remaining = quantity

    sold_units = []
    updated_batches = []

    for batch in batches:

        if remaining <= 0:
            break

        units = list(
            ProductUnitLabel.objects
            .select_for_update()
            .filter(
                product=product,
                batch=batch,
                status=ProductUnitStatusChoices.AVAILABLE,
            )
            .order_by("unit_number")[:remaining]
        )

        if not units:
            continue

        now = timezone.now()

        for unit in units:

            unit.status = ProductUnitStatusChoices.SOLD
            unit.sold_at = now
            unit.sold_by = (
                user if user and getattr(user, "is_authenticated", False)
                else None
            )

            unit.save(update_fields=[
                "status",
                "sold_at",
                "sold_by",
            ])

        sold_count = len(units)

        # SYNC
        sync_everything(product=product, batch=batch)

        batch.refresh_from_db()
        product.refresh_from_db()

        updated_batches.append(batch)

        sold_units.extend(units)

        remaining -= sold_count

    if remaining > 0:
        raise ValidationError({
            "quantity": [
                "Sell failed because enough available unit labels were not found for this product."
            ]
        })

    return {
        "product": product,
        "sold_quantity": len(sold_units),
        "sold_units": sold_units,
        "updated_batches": updated_batches,
    }


# for batch
@transaction.atomic
def remove_batch(batch: ProductBatch) -> ProductBatch:
    try:
        batch = (
            ProductBatch.objects
            .select_for_update()
            .select_related("product")
            .prefetch_related("unit_labels")
            .get(pk=batch.pk)
        )
    except ProductBatch.DoesNotExist:
        raise ValidationError({"detail": ["Batch not found."]})

    if not batch.product_id:
        raise ValidationError({"detail": ["Batch has no product assigned."]})

    if batch.status == BatchStatusChoices.REMOVED:
        raise ValidationError({"detail": ["Batch is already removed."]})

    now = timezone.now()

    batch.unit_labels.filter(
        status__in=[
            ProductUnitStatusChoices.AVAILABLE,
            ProductUnitStatusChoices.OPENED,
        ]
    ).update(
        status=ProductUnitStatusChoices.REMOVED,
        removed_at=now,
    )

    batch.available_quantity = 0
    batch.status = BatchStatusChoices.REMOVED
    batch.save(update_fields=["available_quantity", "status", "updated_at"])

    # _update_product_status(batch.product)
    sync_everything(product=batch.product, batch=batch)

    batch.refresh_from_db()
    batch.product.refresh_from_db()

    return batch


@transaction.atomic
def delete_batch(batch: ProductBatch) -> None:
    try:
        batch = ProductBatch.objects.select_for_update().select_related("product").get(pk=batch.pk)
    except ProductBatch.DoesNotExist:
        raise ValidationError("Batch not found.")

    if not batch.product_id:
        raise ValidationError("Batch has no product assigned.")

    blocked_units = batch.unit_labels.exclude(
        status__in=[
            ProductUnitStatusChoices.AVAILABLE,
            ProductUnitStatusChoices.OPENED,
            ProductUnitStatusChoices.REMOVED,
        ]
    )
    if blocked_units.exists():
        raise ValidationError(
            "This batch cannot be deleted because it contains sold or expired units."
        )

    product = batch.product
    batch.delete()
    _update_product_status(product)



@transaction.atomic
def update_batch_and_labels(batch: ProductBatch, validated_data: dict) -> ProductBatch:
    try:
        batch = (
            ProductBatch.objects
            .select_for_update()
            .select_related("product")
            .prefetch_related("unit_labels")
            .get(pk=batch.pk)
        )
    except ProductBatch.DoesNotExist:
        raise ValidationError("Batch not found.")

    if batch.status == BatchStatusChoices.REMOVED and validated_data.get("status") != BatchStatusChoices.REMOVED:
        raise ValidationError({"status": ["Removed batch cannot be updated."]})

    new_status = validated_data.get("status")
    received_quantity = validated_data.get("received_quantity")
    available_quantity = validated_data.get("available_quantity")

    sold_count = batch.unit_labels.filter(status=ProductUnitStatusChoices.SOLD).count()
    opened_count = batch.unit_labels.filter(status=ProductUnitStatusChoices.OPENED).count()
    removed_count = batch.unit_labels.filter(status=ProductUnitStatusChoices.REMOVED).count()

    if received_quantity is not None:
        if received_quantity < 0:
            raise ValidationError({"received_quantity": ["Received quantity cannot be negative."]})

        min_required = sold_count + opened_count + removed_count
        if received_quantity < min_required:
            raise ValidationError({
                "received_quantity": ["Received quantity cannot be less than sold + opened + removed units."]
            })

        current_total = batch.unit_labels.count()

        if received_quantity > current_total:
            labels_to_create = []
            used_numbers = set(batch.unit_labels.values_list("unit_number", flat=True))
            next_number = 1

            for _ in range(received_quantity - current_total):
                while next_number in used_numbers:
                    next_number += 1
                labels_to_create.append(
                    ProductUnitLabel(
                        product=batch.product,
                        batch=batch,
                        unit_number=next_number,
                        unique_barcode=generate_unique_unit_barcode(),
                        status=ProductUnitStatusChoices.AVAILABLE,
                    )
                )
                used_numbers.add(next_number)

            ProductUnitLabel.objects.bulk_create(labels_to_create)

        elif received_quantity < current_total:
            removable_count = current_total - received_quantity
            removable_labels = batch.unit_labels.filter(
                status=ProductUnitStatusChoices.AVAILABLE
            ).order_by("-unit_number")[:removable_count]

            if removable_labels.count() < removable_count:
                raise ValidationError({
                    "received_quantity": [
                        "Cannot reduce quantity because not enough available unit labels can be removed."
                    ]
                })

            removable_labels.delete()

        batch.received_quantity = received_quantity

    if available_quantity is not None:
        if available_quantity < 0:
            raise ValidationError({"available_quantity": ["Available quantity cannot be negative."]})

        max_available = batch.unit_labels.filter(
            status=ProductUnitStatusChoices.AVAILABLE
        ).count()

        if available_quantity > max_available:
            raise ValidationError({
                "available_quantity": ["Available quantity cannot exceed current available unit labels count."]
            })

        batch.available_quantity = available_quantity

    for field in ["purchase_date", "expiry_date", "unit_price"]:
        if field in validated_data:
            setattr(batch, field, validated_data[field])

    if new_status == BatchStatusChoices.REMOVED:
        return remove_batch(batch)

    # batch.save()
    # _update_batch_status(batch)
    # _update_product_status(batch.product)

    batch.save()

    sync_everything(product=batch.product, batch=batch)

    batch.refresh_from_db()
    batch.product.refresh_from_db()



    return batch




# profit
def get_product_profit(product_id):
    qs = (
        ProductBatch.objects.filter(product_id=product_id)
        .annotate(
            sold_units=Count(
                "unit_labels",
                filter=Q(unit_labels__status=ProductUnitStatusChoices.SOLD)
            ),
            profit_per_unit=ExpressionWrapper(
                F("product__price") - F("unit_price"),
                output_field=DecimalField()
            ),
            batch_profit=ExpressionWrapper(
                F("sold_units") * (F("product__price") - F("unit_price")),
                output_field=DecimalField()
            )
        )
    )

    return qs.aggregate(total_profit=Sum("batch_profit"))




@transaction.atomic
def remove_batch_units_by_quantity(batch: ProductBatch, quantity: int):
    try:
        batch = (
            ProductBatch.objects
            .select_for_update()
            .select_related("product")
            .prefetch_related("unit_labels")
            .get(pk=batch.pk)
        )
    except ProductBatch.DoesNotExist:
        raise ValidationError({"detail": ["Batch not found."]})

    if quantity < 1:
        raise ValidationError({"quantity": ["Quantity must be at least 1."]})

    if batch.status == BatchStatusChoices.REMOVED:
        raise ValidationError({"detail": ["This batch is already removed."]})

    now = timezone.now()

    removable_statuses = [
        ProductUnitStatusChoices.AVAILABLE,
        ProductUnitStatusChoices.OPENED,
        ProductUnitStatusChoices.EXPIRED,
    ]

    removable_units_qs = (
        ProductUnitLabel.objects
        .select_for_update()
        .filter(
            batch=batch,
            status__in=removable_statuses,
        )
        .order_by(
            # available first, then opened, then expired
            models.Case(
                models.When(status=ProductUnitStatusChoices.AVAILABLE, then=0),
                models.When(status=ProductUnitStatusChoices.OPENED, then=1),
                models.When(status=ProductUnitStatusChoices.EXPIRED, then=2),
                default=99,
                output_field=models.IntegerField(),
            ),
            "unit_number",
        )
    )

    removable_units = list(removable_units_qs[:quantity])

    if len(removable_units) < quantity:
        raise ValidationError({
            "quantity": [
                f"Only {len(removable_units)} removable units are available in this batch."
            ]
        })

    available_removed = 0
    removed_ids = []

    for unit in removable_units:
        if unit.status == ProductUnitStatusChoices.AVAILABLE:
            available_removed += 1

        unit.status = ProductUnitStatusChoices.REMOVED
        unit.removed_at = now
        unit.save(update_fields=["status", "removed_at"])
        removed_ids.append(str(unit.id))

    # decrease available_quantity only for AVAILABLE units
    # OPENED already reduced stock before
    # EXPIRED should not reduce stock again
    # if available_removed > 0:
    #     ProductBatch.objects.filter(pk=batch.pk).update(
    #         available_quantity=F("available_quantity") - available_removed
    #     )

    # batch.refresh_from_db()
    # _update_batch_status(batch)
    # _update_product_status(batch.product)

    sync_everything(product=batch.product, batch=batch)

    batch.refresh_from_db()
    batch.product.refresh_from_db()

    return {
        "batch": batch,
        "product": batch.product,
        "removed_quantity": len(removable_units),
        "removed_unit_ids": removed_ids,
        "counts": get_product_unit_status_counts(batch.product),
    }





def rebuild_batch(batch):
    available = ProductUnitLabel.objects.filter(
        batch=batch,
        status=ProductUnitStatusChoices.AVAILABLE
    ).count()

    batch.available_quantity = available
    batch.save(update_fields=["available_quantity"])


def rebuild_all_batches():
    for batch in ProductBatch.objects.all():
        rebuild_batch(batch)



# =========================================================
# STOCK SYNC HELPERS
# =========================================================


def sync_batch_available_quantity(batch):
    available = ProductUnitLabel.objects.filter(
        batch=batch,
        status=ProductUnitStatusChoices.AVAILABLE
    ).count()

    ProductBatch.objects.filter(pk=batch.pk).update(
        available_quantity=available
    )

    return available


# def sync_product_quantity(product):
#     """
#     Sync product.quantity from all batch available_quantity
#     """

#     total_available = ProductBatch.objects.filter(
#         product=product
#     ).aggregate(
#         total=Sum("available_quantity")
#     )["total"] or 0

#     Product.objects.filter(pk=product.pk).update(
#         quantity=total_available
#     )

#     product.quantity = total_available

#     return total_available



# def sync_everything(product=None, batch=None):
#     """
#     Master sync helper
#     """

#     if batch:
#         sync_batch_available_quantity(batch)
#         _update_batch_status(batch)

#         if not product:
#             product = batch.product

#     if product:
#         sync_product_quantity(product)
#         _update_product_status(product)



def sync_everything(product=None, batch=None):

    if batch:
        sync_batch_available_quantity(batch)
        _update_batch_status(batch)

        product = batch.product

    if product:
        sync_product_quantity(product)
        _update_product_status(product)



def sync_product_quantity(product):
    total = ProductUnitLabel.objects.filter(
        product=product,
        status=ProductUnitStatusChoices.AVAILABLE
    ).count()

    Product.objects.filter(pk=product.pk).update(
        quantity=total
    )

    return total