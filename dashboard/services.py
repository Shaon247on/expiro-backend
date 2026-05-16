from datetime import timedelta
from django.db.models import Q
from django.utils import timezone
from products.models import ProductBatch
from products.models import Product, ProductStatusChoices,ProductUnitLabel
from products.models import ProductUnitLabel, ProductUnitStatusChoices
from accounts.models import User
from accounts.enums import RoleChoices
import calendar
from datetime import date
from django.db.models import Count
from django.db.models.functions import ExtractMonth
from django.utils.timezone import now
from dashboard.utils import get_team_user_ids


LOW_STOCK_THRESHOLD = 5




def calculate_percentage_change(current, previous):
    if previous == 0:
        if current == 0:
            return 0.0
        return 100.0   
    return round(((current - previous) / previous) * 100, 2)


def metric_payload(current, previous):
    return {
        "current": current,
        "last_week": previous,
        "difference": current - previous,
        "percentage_change": calculate_percentage_change(current, previous),
    }


def get_active_expiry_filters(start_date, end_date):
    """
    Because active_expiry_date is a Python property, not a DB field,
    we must approximate using DB filters based on your model logic.

    Logic:
    - If opened + track_open_expiry_days + opened_at + open_expiry_days
      => active expiry is opened_at + open_expiry_days
    - Otherwise => use expiry_date

    Since Django ORM cannot directly compute opened_at + open_expiry_days
    without annotation expressions, we handle this in Python where needed.
    """
    queryset = Product.objects.all()
    matched_ids = []

    for product in queryset:
        active_expiry = product.active_expiry_date
        if start_date <= active_expiry <= end_date:
            matched_ids.append(product.id)

    return matched_ids


def count_expiring_soon(base_queryset, today):
    """
    Expiring soon = active expiry within next 3 days, excluding removed items.
    """
    end_date = today + timedelta(days=3)
    count = 0

    for product in base_queryset:
        if product.status == ProductStatusChoices.REMOVED:
            continue

        active_expiry = product.active_expiry_date
        if today <= active_expiry <= end_date:
            count += 1

    return count


def count_low_stock(base_queryset):
    return base_queryset.filter(
        status__in=[ProductStatusChoices.ACTIVE, ProductStatusChoices.OPENED],
        quantity__lte=LOW_STOCK_THRESHOLD
    ).count()


def count_total_products(base_queryset):
    return base_queryset.exclude(status=ProductStatusChoices.REMOVED).count()


def count_waste_prevented(current_queryset, today):
    """
    Temporary heuristic only:
    count products that were expiring soon last week
    but are still not removed and not expired today.

    This is not true waste prevention. For exact analytics,
    use a waste_records or product_actions table.
    """
    last_week_today = today - timedelta(days=7)
    last_week_soon_end = last_week_today + timedelta(days=3)

    count = 0

    for product in current_queryset:
        if product.status == ProductStatusChoices.REMOVED:
            continue

        active_expiry = product.active_expiry_date

        was_expiring_soon_last_week = (
            last_week_today <= active_expiry <= last_week_soon_end
        )
        still_safe_now = active_expiry >= today

        if was_expiring_soon_last_week and still_safe_now:
            count += 1

    return count



def get_dashboard_analytics():
    today = timezone.localdate()
    last_week_day = today - timedelta(days=7)

    current_queryset = Product.objects.all()
    last_week_queryset = Product.objects.filter(created_at__date__lte=last_week_day)

    current_total_products = count_total_products(current_queryset)
    last_week_total_products = count_total_products(last_week_queryset)

    current_expiring_soon = count_expiring_soon(current_queryset, today)
    last_week_expiring_soon = count_expiring_soon(last_week_queryset, last_week_day)

    current_low_stock = count_low_stock(current_queryset)
    last_week_low_stock = count_low_stock(last_week_queryset)

    current_waste_prevented = count_waste_prevented(current_queryset, today)
    last_week_waste_prevented = count_waste_prevented(last_week_queryset, last_week_day)

    return {
        "total_products": metric_payload(current_total_products, last_week_total_products),
        "expiring_soon": metric_payload(current_expiring_soon, last_week_expiring_soon),
        "low_stock": metric_payload(current_low_stock, last_week_low_stock),
        "waste_prevented": metric_payload(current_waste_prevented, last_week_waste_prevented),
    }


# line chart



MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def get_month_end(year: int, month: int) -> date:
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, last_day)


def classify_product_status_for_date(product, reference_date: date):
    """
    Classify product on a given reference date as:
    - safe
    - expiring_soon
    - urgent
    - None (removed or already expired before that date)
    """
    if product.status == ProductStatusChoices.REMOVED:
        return None

    active_expiry = product.active_expiry_date
    if not active_expiry:
        return None

    days_left = (active_expiry - reference_date).days

    if days_left < 0:
        return None
    elif days_left <= 1:
        return "urgent"
    elif days_left <= 3:
        return "expiring_soon"
    else:
        return "safe"


def build_y_axis(values):
    max_value = max(values) if values else 0

    if max_value <= 10:
        chart_max = 10
    else:
        chart_max = ((max_value + 9) // 10) * 10

    return {
        "min": 0,
        "max": chart_max,
        "step_size": 10
    }


from datetime import date
from django.db.models.functions import ExtractMonth

from products.models import ProductBatch
from accounts.enums import RoleChoices


def get_monthly_product_count_line_chart(year, user):

    team_user_ids = get_team_user_ids(user)

    today = date.today()

    batches = ProductBatch.objects.filter(
        product__created_by_id__in=team_user_ids,
        created_at__year=year,
        expiry_date__isnull=False
    )

    safe = [0] * 12
    expiring_soon = [0] * 12
    urgent = [0] * 12

    for batch in batches:

        month = batch.created_at.month - 1
        days_left = (batch.expiry_date - today).days

        # IMPORTANT: same logic as notifications
        if days_left <= 1:
            urgent[month] += 1

        elif days_left <= 3:
            expiring_soon[month] += 1

        else:
            safe[month] += 1

    max_value = max(max(safe), max(expiring_soon), max(urgent), 1)

    return {
        "labels": [
            "Jan","Feb","Mar","Apr","May","Jun",
            "Jul","Aug","Sep","Oct","Nov","Dec"
        ],
        "safe": safe,
        "expiring_soon": expiring_soon,
        "urgent": urgent,
        "y_axis": {
            "min": 0,
            "max": max_value,
            "step_size": max(1, max_value // 5)
        }
    }

    
def get_recent_activities(limit=20):
    return (
        ProductUnitLabel.objects
        .select_related("product", "batch")
        .filter(status=ProductUnitStatusChoices.SOLD)
        .order_by("-sold_at")[:limit]
    )



# recent activity
from datetime import datetime, time
from django.utils import timezone

def normalize_to_datetime(value):
    if value is None:
        return timezone.now()

    if isinstance(value, datetime):
        if timezone.is_naive(value):
            return timezone.make_aware(value, timezone.get_current_timezone())
        return value

    dt = datetime.combine(value, time.min)
    return timezone.make_aware(dt, timezone.get_current_timezone())

def get_recent_activities(limit=20):
    activities = []

    # 🔴 SOLD UNITS (FIXED VERSION)
    sold_units = (
        ProductUnitLabel.objects
        .select_related("product", "batch", "sold_by")
        .filter(status=ProductUnitStatusChoices.SOLD)
        .order_by("-sold_at")[:limit]
    )

    for unit in sold_units:
        activities.append({
            "user": unit.sold_by.name if unit.sold_by else "-",
            "product": unit.product.name,
            "quantity": 1,
            "action": "sold",
            "datetime": normalize_to_datetime(unit.sold_at),
            "tracking_no": unit.batch.batch_code if unit.batch else None,
            "unique_barcode": unit.unique_barcode,
            "price": unit.product.price,
        })

    # 🟡 OPENED UNITS (example)
    opened_units = (
        ProductUnitLabel.objects
        .select_related("product", "batch")
        .filter(status=ProductUnitStatusChoices.OPENED)
        .order_by("-opened_at")[:limit]
    )

    for unit in opened_units:
        activities.append({
            "user": "-",
            "product": unit.product.name,
            "quantity": 1,
            "action": "opened",
            "datetime": normalize_to_datetime(unit.opened_at),
            "tracking_no": unit.batch.batch_code if unit.batch else None,
            "unique_barcode": unit.unique_barcode,
            "price": unit.product.price,
        })

    # 🔵 BATCH CREATED
    batches = (
        ProductBatch.objects
        .select_related("product")
        .order_by("-created_at")[:limit]
    )

    for batch in batches:
        activities.append({
            "user": "-",
            "product": batch.product.name,
            "quantity": batch.received_quantity,
            "action": "batch_created",
            "datetime": normalize_to_datetime(batch.created_at),
            "tracking_no": batch.batch_code,
            "unique_barcode": None,
            "price": batch.product.price,
        })

    # 🟢 PRODUCT CREATED
    products = (
        Product.objects
        .select_related("created_by")
        .order_by("-created_at")[:limit]
    )

    for product in products:
        activities.append({
            "user": product.created_by.name if product.created_by else "-",
            "product": product.name,
            "quantity": product.quantity,
            "action": "product_created",
            "datetime": normalize_to_datetime(product.created_at),
            "tracking_no": None,
            "unique_barcode": None,
            "price": product.price,
        })

    # 🔥 SORT
    activities = sorted(
        activities,
        key=lambda x: x["datetime"] or timezone.now(),
        reverse=True
    )

    return activities[:limit]