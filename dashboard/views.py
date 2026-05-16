from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import (
    Q,
    F,
    Sum,
    Count,
    Subquery,
    OuterRef,
    CharField,
    FloatField,
    IntegerField,
    DecimalField,
    ExpressionWrapper,
)
from django.db.models.functions import (
    Coalesce,
)

from django.shortcuts import render
from django.utils import timezone

from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.enums import RoleChoices
from accounts.models import User

from common.permissions import (
    IsSuperAdmin,
    IsAdminOnly,
    IsStaf,
    IsAdminOrStaff,
)

from products.models import (
    Product,
    ProductBatch,
    ProductUnitLabel,
    ProductUnitStatusChoices,
)

from products.permissions import IsAdminOnly

from subscriptions.models import Subscription

from .serializers import (
    DashboardAnalyticsSerializer,
    AdminListSerializer,
    RecentActivitySerializer,
    ProductMonthlyStatusLineChartSerializer,
    RecentSubscriptionSerializer,
)

from .services import (
    get_dashboard_analytics,
    get_monthly_product_count_line_chart,
    normalize_to_datetime,
    get_recent_activities,
)


class ProductMonthlyStatusLineChartView(APIView):
    permission_classes = [IsAdminOrStaff]

    def get(self, request):
        year_param = request.query_params.get("year")

        try:
            year = int(year_param) if year_param else timezone.now().year
        except ValueError:
            return Response(
                {
                    "success": False,
                    "message": "Year must be a valid integer."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        data = get_monthly_product_count_line_chart(
            year=year,
            user=request.user
        )

        serializer = ProductMonthlyStatusLineChartSerializer(data)

        return Response(
            {
                "success": True,
                "message": "Monthly product count line chart fetched successfully.",
                "data": serializer.data,
            },
            status=status.HTTP_200_OK
        )

        

class AdminListView(generics.ListAPIView):
    permission_classes = [IsSuperAdmin]
    serializer_class = AdminListSerializer

    def get_queryset(self):
        current_subscription = Subscription.objects.filter(
            user=OuterRef("pk"),
            status=Subscription.STATUS_ACTIVE,
        ).order_by("-created_at")

        queryset = (
            User.objects.filter(role=RoleChoices.ADMIN)
            .annotate(
                total_staff_added=Count(
                    "sent_staff_invitations",
                    filter=Q(sent_staff_invitations__user__role=RoleChoices.STAFF),
                    distinct=True,
                ),
                current_plan_name=Subquery(
                    current_subscription.values("plan__name")[:1],
                    output_field=CharField(),
                ),
                current_plan_type=Subquery(
                    current_subscription.values("plan__plan_type")[:1],
                    output_field=CharField(),
                ),
                current_plan_price=Subquery(
                    current_subscription.values("plan__price_monthly")[:1],
                    output_field=DecimalField(max_digits=12, decimal_places=2),
                ),
                current_billing_cycle=Subquery(
                    current_subscription.values("billing_cycle")[:1],
                    output_field=CharField(),
                ),
                current_subscription_status=Subquery(
                    current_subscription.values("status")[:1],
                    output_field=CharField(),
                ),
            )
            .order_by("-date_joined")
        )

        search = (self.request.query_params.get("search") or "").strip()
        is_active = self.request.query_params.get("is_active")
        ban_status = (self.request.query_params.get("ban_status") or "").strip()
        plan_type = (self.request.query_params.get("plan_type") or "").strip()

        if search:
            queryset = queryset.filter(
                Q(name__icontains=search)
                | Q(email__icontains=search)
                | Q(phone__icontains=search)
            )

        if is_active is not None:
            value = is_active.strip().lower()
            if value == "true":
                queryset = queryset.filter(is_active=True)
            elif value == "false":
                queryset = queryset.filter(is_active=False)

        if ban_status:
            value = ban_status.lower()
            if value == "banned":
                queryset = queryset.filter(is_active=False)
            elif value == "unbanned":
                queryset = queryset.filter(is_active=True)

        if plan_type:
            queryset = queryset.filter(
                subscription__plan__plan_type=plan_type,
                subscription__status=Subscription.STATUS_ACTIVE,
            ).distinct()

        return queryset  





class DashboardAnalyticsView(APIView):
    permission_classes = [IsAdminOrStaff]

    # =====================================
    # STRICT TEAM SCOPING
    # =====================================

    def get_team_user_ids(self, user):

        # ADMIN
        if user.role == RoleChoices.ADMIN:

            staff_ids = User.objects.filter(
                role=RoleChoices.STAFF,
                staff_invitation__invited_by=user
            ).values_list("id", flat=True)

            return list(staff_ids) + [user.id]

        # STAFF
        elif user.role == RoleChoices.STAFF:

            invitation = getattr(user, "staff_invitation", None)

            admin = (
                invitation.invited_by
                if invitation and invitation.invited_by
                else None
            )

            if admin:
                return [user.id, admin.id]

            return [user.id]

        # OTHER
        return [user.id]

    def get(self, request):

        try:
            today = timezone.now().date()

            current_month_start = today.replace(day=1)

            last_month_end = current_month_start - timedelta(days=1)

            last_month_start = last_month_end.replace(day=1)

            user = request.user

            # =====================================
            # SAFE TEAM IDS
            # =====================================

            team_user_ids = self.get_team_user_ids(user)

            # =====================================
            # TOTAL STAFF
            # ONLY STAFF UNDER THIS ADMIN
            # =====================================

            # =====================================
            # TOTAL STAFF
            # =====================================

            if user.role == RoleChoices.ADMIN:

                total_user = User.objects.filter(
                    role=RoleChoices.STAFF,
                    staff_invitation__invited_by=user,
                    staff_invitation__is_used=True,   # ✅ IMPORTANT FIX
                    is_active=True
                ).count()

            else:
                total_user = 0

            # =====================================
            # PRODUCTS
            # =====================================

            current_products = Product.objects.filter(
                is_deleted=False,
                created_by_id__in=team_user_ids,
                created_at__date__gte=current_month_start
            ).count()

            last_products = Product.objects.filter(
                is_deleted=False,
                created_by_id__in=team_user_ids,
                created_at__date__range=[last_month_start, last_month_end]
            ).count()

            product_diff = current_products - last_products

            # =====================================
            # TOTAL PRODUCTS
            # =====================================

            total_products = Product.objects.filter(
                is_deleted=False,
                created_by_id__in=team_user_ids
            ).count()

            # =====================================
            # TOTAL BATCHES
            # =====================================

            total_batches = ProductBatch.objects.filter(
                product__created_by_id__in=team_user_ids
            ).count()

            # =====================================
            # TOTAL UNITS
            # =====================================

            current_units = ProductUnitLabel.objects.filter(
                product__created_by_id__in=team_user_ids,
                product__is_deleted=False
            ).count()

            last_units = ProductUnitLabel.objects.filter(
                product__created_by_id__in=team_user_ids,
                product__is_deleted=False,
                created_at__date__range=[last_month_start, last_month_end]
            ).count()

            unit_diff = current_units - last_units

            # lifetime total units count (inventory growth)

            # total_units = ProductUnitLabel.objects.filter(
            #     product__created_by_id__in=team_user_ids,
            #     product__is_deleted=False
            # ).count()

            # available units count (inventory growth)

            available_units = ProductUnitLabel.objects.filter(
                product__created_by_id__in=team_user_ids,
                product__is_deleted=False,
                status=ProductUnitStatusChoices.AVAILABLE
            ).count()

            last_available_units = ProductUnitLabel.objects.filter(
                product__created_by_id__in=team_user_ids,
                product__is_deleted=False,
                status=ProductUnitStatusChoices.AVAILABLE,
                created_at__date__range=[last_month_start, last_month_end]
            ).count()

            unit_diff = available_units - last_available_units

            # =====================================
            # SOLD UNITS
            # =====================================

            current_sold_units = ProductUnitLabel.objects.filter(
                product__created_by_id__in=team_user_ids,
                status=ProductUnitStatusChoices.SOLD,
                sold_at__date__gte=current_month_start
            ).count()

            last_sold_units = ProductUnitLabel.objects.filter(
                product__created_by_id__in=team_user_ids,
                status=ProductUnitStatusChoices.SOLD,
                sold_at__date__range=[last_month_start, last_month_end]
            ).count()

            sold_diff = current_sold_units - last_sold_units

            sold_units = ProductUnitLabel.objects.filter(
                product__created_by_id__in=team_user_ids,
                product__is_deleted=False,
                status=ProductUnitStatusChoices.SOLD
            ).count()

            # =====================================
            # PROFITS
            # =====================================
            # =====================================
            # TOTAL STAFF ANALYTICS
            # =====================================

            if user.role == RoleChoices.ADMIN:
                current_staff = User.objects.filter(
                    role=RoleChoices.STAFF,
                    staff_invitation__invited_by=user,
                    staff_invitation__is_used=True,
                    is_active=True,
                    date_joined__date__gte=current_month_start,
                ).count()

                last_staff = User.objects.filter(
                    role=RoleChoices.STAFF,
                    staff_invitation__invited_by=user,
                    staff_invitation__is_used=True,
                    is_active=True,
                    date_joined__date__range=[last_month_start, last_month_end],
                ).count()

                total_staff = User.objects.filter(
                    role=RoleChoices.STAFF,
                    staff_invitation__invited_by=user,
                    staff_invitation__is_used=True,
                    is_active=True,
                ).count()

            else:
                current_staff = 0
                last_staff = 0
                total_staff = 0

            staff_diff = current_staff - last_staff
            last_profit = (
                ProductUnitLabel.objects.filter(
                    product__created_by_id__in=team_user_ids,
                    status=ProductUnitStatusChoices.SOLD,
                    sold_at__date__range=[last_month_start, last_month_end],
                )
                .aggregate(
                    total=Sum(
                        ExpressionWrapper(
                            F("product__price") - F("batch__unit_price"),
                            output_field=DecimalField(
                                max_digits=12,
                                decimal_places=2
                            )
                        )
                    )
                )["total"] or Decimal("0.00")
            )

            total_profit = (
                ProductUnitLabel.objects.filter(
                    product__created_by_id__in=team_user_ids,
                    status=ProductUnitStatusChoices.SOLD,
                )
                .aggregate(
                    total=Sum(
                        ExpressionWrapper(
                            F("product__price") - F("batch__unit_price"),
                            output_field=DecimalField(
                                max_digits=12,
                                decimal_places=2
                            )
                        )
                    )
                )["total"] or Decimal("0.00")
            )

            # profit_diff = current_profit - last_profit

            # =====================================
            # RESPONSE
            # =====================================

            data = {
                "total_user": total_user,

                "total_products": {
                    "total": total_products,
                    "difference": abs(product_diff),
                    "trend": "up" if product_diff >= 0 else "down",
                    "message": f"{abs(product_diff)} vs last month",
                },
                # life time total units (inventory growth)
                # "total_units": {
                #     "total": total_units,
                #     "difference": abs(unit_diff),
                #     "trend": "up" if unit_diff >= 0 else "down",
                #     "message": f"{abs(unit_diff)} inventory growth",
                # },

                # available units

                "total_units": {
                    "total": available_units,
                    "difference": abs(unit_diff),
                    "trend": "up" if unit_diff >= 0 else "down",
                    "message": f"{abs(unit_diff)} available stock change",
                },

                "sold_units": {
                    "total": sold_units,
                    "difference": abs(sold_diff),
                    "trend": "up" if sold_diff >= 0 else "down",
                    "message": f"{abs(sold_diff)} wastage reduced",
                },

                "total_staff": {
                    "total": total_staff,
                    "difference": abs(staff_diff),
                    "trend": "up" if staff_diff >= 0 else "down",
                    "message": (
                        f"{abs(staff_diff)} staff added"
                        if staff_diff >= 0
                        else f"{abs(staff_diff)} staff reduced"
                    ),
                },

                "total_batches": total_batches,
            }

            return Response({
                "success": True,
                "message": "Dashboard analytics fetched successfully.",
                "data": data,
            })

        except Exception as e:

            return Response({
                "success": False,
                "message": "Something went wrong while fetching dashboard analytics.",
                "errors": {
                    "detail": str(e)
                },
            }, status=500)





class RecentActivityView(APIView):
    permission_classes = [IsAdminOrStaff]

    def get(self, request):
        try:
            limit = int(request.query_params.get("limit", 10))
            limit = max(1, min(limit, 100))

            activities = self.get_recent_activities(
                user=request.user,
                limit=limit
            )

            return Response(
                {
                    "success": True,
                    "message": "Recent activities fetched successfully.",
                    "count": len(activities),
                    "data": activities,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {
                    "success": False,
                    "message": "Failed to fetch recent activities.",
                    "errors": {"detail": str(e)},
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


    def get_recent_activities(self, user=None, limit=10):
        if not user:
            return []

        # =========================
        # BUILD ALLOWED USERS
        # =========================
        if user.role == RoleChoices.ADMIN:
            staff_ids = User.objects.filter(
                staff_invitation__invited_by=user,
                role=RoleChoices.STAFF
            ).values_list("id", flat=True)

            allowed_user_ids = list(staff_ids) + [user.id]

        elif user.role == RoleChoices.STAFF:
            admin = getattr(user.staff_invitation, "invited_by", None)

            allowed_user_ids = [user.id]

            if admin:
                allowed_user_ids.append(admin.id)

        else:
            allowed_user_ids = [user.id]

        activities = []

        # =========================
        # PRODUCT CREATED
        # =========================
        products = (
            Product.objects
            .select_related("created_by")
            .filter(created_by_id__in=allowed_user_ids)
            .order_by("-created_at")[:limit]
        )

        for p in products:
            activities.append({
                "user": p.created_by.name if p.created_by else "-",
                "product": p.name,
                "quantity": p.quantity,
                "action": "product_created",
                "created_at": p.created_at,
                "tracking_no": None,
                "unique_barcode": None,
                "price": str(p.price),
            })

        # =========================
        # BATCH CREATED
        # =========================
        batches = (
            ProductBatch.objects
            .select_related("product", "product__created_by")
            .filter(product__created_by_id__in=allowed_user_ids)
            .order_by("-created_at")[:limit]
        )

        for b in batches:
            activities.append({
                "user": (
                    b.product.created_by.name
                    if b.product and b.product.created_by
                    else "-"
                ),
                "product": b.product.name,
                "quantity": b.received_quantity,
                "action": "batch_created",
                "created_at": b.created_at,
                "tracking_no": b.batch_code,
                "unique_barcode": None,
                "price": str(b.product.price),
            })

        # =========================
        # SOLD UNITS (GROUPED)
        # =========================
        sold_units = (
            ProductUnitLabel.objects
            .select_related("product", "batch", "sold_by")
            .filter(
                status=ProductUnitStatusChoices.SOLD,
                sold_by_id__in=allowed_user_ids
            )
            .values(
                "product__name",
                "product__price",
                "batch__batch_code",
                "sold_by__name",
                "sold_at",
            )
            .annotate(
                quantity=Count("id")
            )
            .order_by("-sold_at")[:limit]
        )

        for u in sold_units:
            activities.append({
                "user": u["sold_by__name"] or "-",
                "product": u["product__name"],
                "quantity": u["quantity"],   
                "action": "sold",
                "created_at": u["sold_at"],
                "tracking_no": u["batch__batch_code"],
                "unique_barcode": None,
                "price": str(u["product__price"]),
            })

        # =========================
        # OPENED UNITS
        # =========================
        opened_units = (
            ProductUnitLabel.objects
            .select_related("product", "batch")
            .filter(
                status=ProductUnitStatusChoices.OPENED,
                product__created_by_id__in=allowed_user_ids
            )
            .order_by("-opened_at")[:limit]
        )

        for u in opened_units:
            activities.append({
                "user": "-",
                "product": u.product.name,
                "quantity": 1,
                "action": "opened",
                "created_at": u.opened_at,
                "tracking_no": u.batch.batch_code if u.batch else None,
                "unique_barcode": u.unique_barcode,
                "price": str(u.product.price),
            })

        # =========================
        # SAFE DATETIME CONVERSION
        # =========================
        for activity in activities:

            created_at = activity.get("created_at")

            if created_at is None:
                activity["created_at"] = timezone.now()
                continue

            # date -> datetime
            if not isinstance(created_at, datetime):
                created_at = datetime.combine(
                    created_at,
                    datetime.min.time()
                )

            # naive -> aware
            if timezone.is_naive(created_at):
                created_at = timezone.make_aware(
                    created_at,
                    timezone.get_current_timezone()
                )

            activity["created_at"] = created_at

        # =========================
        # FINAL SORT
        # =========================
        activities = sorted(
            activities,
            key=lambda x: x["created_at"],
            reverse=True
        )

        return activities[:limit]


        
# recenet views
class RecentActivityAdminView(APIView):
    permission_classes = [IsAdminOnly]

    def get(self, request):
        try:
            raw_limit = request.query_params.get("limit", 20)

            try:
                limit = int(raw_limit)
            except (TypeError, ValueError):
                limit = 20

            if limit < 1:
                limit = 20

            if limit > 100:
                limit = 100

            user = request.user

            # =========================
            # FIX: TEAM SCOPING
            # =========================

            if user.role == RoleChoices.ADMIN:
                staff_ids = User.objects.filter(
                    role=RoleChoices.STAFF,
                    staff_invitation__invited_by=user
                ).values_list("id", flat=True)

                team_user_ids = list(staff_ids) + [user.id]

            elif user.role == RoleChoices.STAFF:
                admin = getattr(user.staff_invitation, "invited_by", None)

                if admin:
                    team_user_ids = [user.id, admin.id]
                else:
                    team_user_ids = [user.id]

            else:
                team_user_ids = [user.id]

            # 🔥 FIXED: pass scope into function
            data = get_recent_activities(
                limit=limit,
                user_ids=team_user_ids
            )

            serializer = RecentActivitySerializer(
                data,
                many=True,
                context={"request": request},
            )

            return Response(
                {
                    "success": True,
                    "message": "Recent activities fetched successfully.",
                    "count": len(data),
                    "data": serializer.data,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {
                    "success": False,
                    "message": "Failed to fetch recent activities.",
                    "errors": {"detail": str(e)},
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
# ban 

class AdminStatusUpdateView(generics.GenericAPIView):
    permission_classes = [IsSuperAdmin]

    def patch(self, request, admin_id, *args, **kwargs):
        try:
            is_active = request.data.get("is_active")

            # Convert string to boolean
            if isinstance(is_active, str):
                is_active = is_active.lower() == "true"

            if is_active is None:
                return Response(
                    {
                        "success": False,
                        "message": "is_active field is required.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if not isinstance(is_active, bool):
                return Response(
                    {
                        "success": False,
                        "message": "is_active must be true or false.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                admin = User.objects.get(id=admin_id, role=RoleChoices.ADMIN)
            except User.DoesNotExist:
                return Response(
                    {
                        "success": False,
                        "message": "Admin not found.",
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Prevent self-ban
            if request.user.id == admin.id and is_active is False:
                return Response(
                    {
                        "success": False,
                        "message": "You cannot ban yourself.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Already same state
            if admin.is_active == is_active:
                return Response(
                    {
                        "success": False,
                        "message": f"Admin is already {'active' if is_active else 'banned'}.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Prevent banning last admin
            if is_active is False:
                active_admins = User.objects.filter(
                    role=RoleChoices.ADMIN, is_active=True
                ).count()

                if active_admins == 1:
                    return Response(
                        {
                            "success": False,
                            "message": "Cannot ban the last active admin.",
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            admin.is_active = is_active
            admin.save(update_fields=["is_active"])

            return Response(
                {
                    "success": True,
                    "message": f"Admin {'unbanned' if is_active else 'banned'} successfully.",
                    "is_active": admin.is_active,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {
                    "success": False,
                    "message": "Something went wrong.",
                    "errors": {"detail": str(e)},
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

from django.db.models import Count
from rest_framework.views import APIView
from rest_framework.response import Response

from subscriptions.models import Subscription, SubscriptionInvoice, Plan
from common.permissions import IsSuperAdmin


class SubscriptionAnalyticsView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        try:
            # 🔹 Plan-wise subscription count (FIXED)
            plan_counts = (
                Subscription.objects
                .values("plan__plan_type")
                .annotate(count=Count("id"))
            )

            plan_data = {
                Plan.PLAN_FREE: 0,
                Plan.PLAN_STARTER: 0,
                Plan.PLAN_PROFESSIONAL: 0,
                Plan.PLAN_ENTERPRISE: 0,
            }

            for item in plan_counts:
                plan_type = item["plan__plan_type"]
                if plan_type in plan_data:
                    plan_data[plan_type] = item["count"]

            # 🔹 Invoice count (no status field → group by plan or billing_cycle)
            transaction_counts = (
                SubscriptionInvoice.objects
                .values("billing_cycle")
                .annotate(count=Count("id"))
            )

            transaction_data = {
                "monthly": 0,
                "yearly": 0,
            }

            for item in transaction_counts:
                transaction_data[item["billing_cycle"]] = item["count"]

            return Response({
                "success": True,
                "data": {
                    "plans": plan_data,
                    "transactions": transaction_data,
                }
            })

        except Exception as e:
            return Response({
                "success": False,
                "error": str(e)
            }, status=500)

from django.db.models import Count
from django.db.models.functions import TruncDate
from rest_framework.views import APIView
from rest_framework.response import Response

from subscriptions.models import Subscription
from common.permissions import IsSuperAdmin


class SubscriptionReportView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        try:
            date_from = request.GET.get("date_from")
            date_to = request.GET.get("date_to")

            qs = Subscription.objects.all()

            if date_from:
                qs = qs.filter(created_at__date__gte=date_from)

            if date_to:
                qs = qs.filter(created_at__date__lte=date_to)

            day_wise = (
                qs.annotate(day=TruncDate("created_at"))
                .values("day")
                .annotate(total=Count("id"))
                .order_by("day")
            )

            return Response({
                "success": True,
                "total_subscriptions": qs.count(),
                "day_wise": list(day_wise)
            })

        except Exception as e:
            return Response({
                "success": False,
                "error": str(e)
            }, status=500)


class RecentSubscriptionListView(generics.ListAPIView):
    permission_classes = [IsSuperAdmin]
    serializer_class = RecentSubscriptionSerializer

    def get_queryset(self):
        qs = Subscription.objects.select_related("user", "plan").order_by("-created_at")

        search = self.request.GET.get("search")
        status_param = self.request.GET.get("status")
        plan_type = self.request.GET.get("plan_type")

        if search:
            qs = qs.filter(
                Q(user__name__icontains=search) |
                Q(user__email__icontains=search)
            )

        if status_param:
            qs = qs.filter(status=status_param)

        if plan_type:
            qs = qs.filter(plan__plan_type=plan_type)

        return qs