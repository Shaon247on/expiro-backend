

from datetime import date, timedelta

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from alerts.models import (
    InventorySnapshot,
    ProductNotification,
    NotificationTypeChoices,
)

from products.models import (
    Product,
    ProductBatch,
    BatchStatusChoices,
)
from django.contrib.auth import get_user_model

User = get_user_model()
from core.utils import get_team_user_ids


# =========================
# CONFIG
# =========================

DEFAULT_LOW_STOCK_THRESHOLD = 10


# =========================
# HELPERS
# =========================

def _classify_product(product, low_stock_threshold=DEFAULT_LOW_STOCK_THRESHOLD):
    current_status = getattr(product, "products_status", None)

    total_available = product.batches.filter(
        status__in=[BatchStatusChoices.AVAILABLE, BatchStatusChoices.OPENED]
    ).aggregate(
        total=Sum("available_quantity")
    )["total"] or 0

    is_active = current_status in ["urgent", "expiring_soon", "safe_item", "open_item"]
    is_expiring_soon = current_status in ["urgent", "expiring_soon"]
    is_low_stock = (total_available <= low_stock_threshold and current_status != "remove_item")
    is_open_product = current_status == "open_item"

    return {
        "is_active": is_active,
        "is_expiring_soon": is_expiring_soon,
        "is_low_stock": is_low_stock,
        "is_open_product": is_open_product,
        "total_available": total_available,
    }


def compare_value(current_value, previous_value):
    delta = current_value - previous_value

    if delta > 0:
        direction = "up"
        sign = "+"
    elif delta < 0:
        direction = "down"
        sign = "-"
    else:
        direction = "same"
        sign = ""

    return {
        "current": current_value,
        "previous": previous_value,
        "difference": abs(delta),
        "direction": direction,
        "display": f"{sign}{abs(delta)}" if delta != 0 else "0",
    }


# =========================
# SNAPSHOT METRICS
# =========================

def calculate_inventory_metrics(user, low_stock_threshold=DEFAULT_LOW_STOCK_THRESHOLD):
    team_user_ids = get_team_user_ids(user)

    products = Product.objects.filter(
        created_by_id__in=team_user_ids,
        is_deleted=False
    )

    total_active_products = 0
    expiring_soon_products = 0
    low_stock_products = 0
    open_products = 0

    for product in products:
        info = _classify_product(product, low_stock_threshold)

        if info["is_active"]:
            total_active_products += 1
        if info["is_expiring_soon"]:
            expiring_soon_products += 1
        if info["is_low_stock"]:
            low_stock_products += 1
        if info["is_open_product"]:
            open_products += 1

    return {
        "total_active_products": total_active_products,
        "expiring_soon_products": expiring_soon_products,
        "low_stock_products": low_stock_products,
        "open_products": open_products,
    }


# =========================
# SNAPSHOT CREATION
# =========================

@transaction.atomic
def create_or_update_today_snapshot(user, low_stock_threshold=DEFAULT_LOW_STOCK_THRESHOLD):
    metrics = calculate_inventory_metrics(
        user=user,
        low_stock_threshold=low_stock_threshold
    )

    snapshot, _ = InventorySnapshot.objects.update_or_create(
        snapshot_date=date.today(),
        defaults=metrics,
    )

    return snapshot


# =========================
# DASHBOARD SUMMARY
# =========================

def get_dashboard_summary(user, low_stock_threshold=DEFAULT_LOW_STOCK_THRESHOLD):
    today_snapshot = create_or_update_today_snapshot(
        user=user,
        low_stock_threshold=low_stock_threshold
    )

    last_week_date = date.today() - timedelta(days=7)

    last_week_snapshot = InventorySnapshot.objects.filter(
        snapshot_date=last_week_date
    ).first()

    previous = {
        "total_active_products": getattr(last_week_snapshot, "total_active_products", 0),
        "expiring_soon_products": getattr(last_week_snapshot, "expiring_soon_products", 0),
        "low_stock_products": getattr(last_week_snapshot, "low_stock_products", 0),
        "open_products": getattr(last_week_snapshot, "open_products", 0),
    }

    current = {
        "total_active_products": today_snapshot.total_active_products,
        "expiring_soon_products": today_snapshot.expiring_soon_products,
        "low_stock_products": today_snapshot.low_stock_products,
        "open_products": today_snapshot.open_products,
    }

    return {
        "summary": {
            "total_active_products": compare_value(current["total_active_products"], previous["total_active_products"]),
            "expiring_soon_products": compare_value(current["expiring_soon_products"], previous["expiring_soon_products"]),
            "low_stock_products": compare_value(current["low_stock_products"], previous["low_stock_products"]),
            "open_products": compare_value(current["open_products"], previous["open_products"]),
        },
        "snapshot_date": today_snapshot.snapshot_date,
        "comparison_date": last_week_date,
    }


# =========================
# EXPIRY HANDLING
# =========================

@transaction.atomic
def update_expired_batch_statuses():
    today = date.today()

    ProductBatch.objects.filter(
        expiry_date__lt=today
    ).exclude(
        status=BatchStatusChoices.EXPIRED
    ).update(
        status=BatchStatusChoices.EXPIRED
    )


# =========================
# NOTIFICATIONS
# =========================
def generate_alert_notifications(low_stock_threshold=DEFAULT_LOW_STOCK_THRESHOLD):
    today = date.today()

    update_expired_batch_statuses()

    created_notifications = []

    # =====================================================
    # STEP 1: PROCESS ONLY TEAM PRODUCTS
    # =====================================================
    all_users = User.objects.filter(is_active=True)

    for user in all_users:

        team_user_ids = get_team_user_ids(user)

        # =====================================================
        # EXPIRE + URGENT ALERTS
        # =====================================================
        batches = ProductBatch.objects.select_related(
            "product",
            "product__category",
            "product__created_by"
        ).filter(
            product__created_by_id__in=team_user_ids,
            available_quantity__gt=0,
            status__in=[BatchStatusChoices.AVAILABLE, BatchStatusChoices.OPENED]
        )

        for batch in batches:
            product = batch.product

            if not product or not product.created_by:
                continue

            if not batch.expiry_date:
                continue

            days_left = (batch.expiry_date - today).days

            if days_left < 0:
                continue

            # =========================
            # URGENT (NEW IMPROVED)
            # =========================
            if days_left <= 1:
                notif_type = NotificationTypeChoices.URGENT
                title = "Urgent expiry alert"
                message = f"{product.name} expires today or tomorrow"

            # =========================
            # EXPIRING SOON
            # =========================
            elif days_left <= 3:
                notif_type = NotificationTypeChoices.EXPIRING_SOON
                title = "Expiring soon"
                message = f"{product.name} will expire on {batch.expiry_date}"

            else:
                continue

            alert_key = f"{notif_type}:{product.created_by_id}:{batch.id}:{batch.expiry_date}"

            notification, created = ProductNotification.objects.get_or_create(
                alert_key=alert_key,
                defaults={
                    "product": product,
                    "batch": batch,
                    "created_by": product.created_by,
                    "notification_type": notif_type,
                    "title": title,
                    "message": message,
                },
            )

            if created:
                created_notifications.append(notification)

        # =====================================================
        # LOW STOCK ALERT
        # =====================================================
        products = Product.objects.filter(
            is_deleted=False,
            created_by_id__in=team_user_ids
        ).select_related("created_by")

        for product in products:

            total_available = product.batches.filter(
                status__in=[BatchStatusChoices.AVAILABLE, BatchStatusChoices.OPENED]
            ).aggregate(
                total=Sum("available_quantity")
            )["total"] or 0

            if total_available <= low_stock_threshold:

                alert_key = f"low_stock:{product.created_by_id}:{product.id}"

                notification, created = ProductNotification.objects.get_or_create(
                    alert_key=alert_key,
                    defaults={
                        "product": product,
                        "batch": None,
                        "created_by": product.created_by,
                        "notification_type": NotificationTypeChoices.LOW_STOCK,
                        "title": "Low stock alert",
                        "message": f"{product.name} low stock: {total_available}",
                    },
                )

                if created:
                    created_notifications.append(notification)

    return created_notifications