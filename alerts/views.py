from rest_framework.views import APIView
from rest_framework import generics, status
from alerts.models import ProductNotification
from alerts.services import get_dashboard_summary, generate_alert_notifications
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.db.models import Q
from common.pagination import CustomPagination
from .serializers import ProductNotificationSerializer,ProductNotificationDetaislsSerializer,DashboardSummarySerializer
from core.utils import get_team_user_ids
from products.models import ProductBatch
from alerts.services import DEFAULT_LOW_STOCK_THRESHOLD

from products.models import Product, ProductBatch, BatchStatusChoices
from django.db.models import Sum
from core.utils import get_team_user_ids
from django.contrib.auth import get_user_model

User = get_user_model()




class DashboardAlertSummaryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            generate_alert_notifications()

            user = request.user

            team_user_ids = get_team_user_ids(user)

            summary_data = get_dashboard_summary(
                user=user,
                low_stock_threshold=DEFAULT_LOW_STOCK_THRESHOLD
            )

            serializer = DashboardSummarySerializer(summary_data)

            unread_count = ProductNotification.objects.filter(
                created_by_id__in=team_user_ids,  
                is_read=False
            ).count()

            return Response({
                "message": "Alert summary fetched successfully.",
                "unread_notifications": unread_count,
                "data": serializer.data,
            })

        except Exception as e:
            return Response({
                "message": "Something went wrong while fetching alert summary.",
                "error": str(e),
            }, status=500)


            
class ProductNotificationListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ProductNotificationSerializer
    pagination_class = CustomPagination

    def get_queryset(self):

        user = self.request.user
        team_user_ids = get_team_user_ids(user)

        queryset = (
            ProductNotification.objects
            .select_related("product", "product__category", "created_by")
            .filter(
                Q(created_by_id__in=team_user_ids) |
                Q(product__created_by_id__in=team_user_ids)
            )
            .order_by("-created_at")
        )

        notification_type = self.request.query_params.get("type")
        is_read = self.request.query_params.get("is_read")
        status_param = self.request.query_params.get("status")

        if notification_type:
            queryset = queryset.filter(notification_type=notification_type.strip())

        if is_read is not None:
            is_read_value = is_read.strip().lower()

            if is_read_value == "true":
                queryset = queryset.filter(is_read=True)
            elif is_read_value == "false":
                queryset = queryset.filter(is_read=False)

        if status_param:
            status_value = status_param.strip().lower()

            if status_value == "read":
                queryset = queryset.filter(is_read=True)
            elif status_value == "unread":
                queryset = queryset.filter(is_read=False)

        return queryset

    def list(self, request, *args, **kwargs):
        try:

            generate_alert_notifications()

            queryset = self.filter_queryset(self.get_queryset())

            user = request.user

            team_user_ids = get_team_user_ids(user)
            unread_count = ProductNotification.objects.filter(
                created_by_id__in=team_user_ids,
                is_read=False
            ).count()

            page = self.paginate_queryset(queryset)

            if page is not None:
                serializer = self.get_serializer(page, many=True)

                self.paginator.message = "Notifications fetched successfully."

                self.paginator.extra_data = {
                    "unread_count": unread_count,
                }

                return self.paginator.get_paginated_response(serializer.data)

            serializer = self.get_serializer(queryset, many=True)

            return Response(
                {
                    "message": "Notifications fetched successfully.",
                    "count": queryset.count(),
                    "unread_count": unread_count,
                    "results": serializer.data,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {
                    "success": False,
                    "message": "Something went wrong while fetching notifications.",
                    "errors": {
                        "detail": [str(e)]
                    },
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class MarkNotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):

        try:

            user = request.user

            team_user_ids = get_team_user_ids(user)

            notification = ProductNotification.objects.filter(
                pk=pk,
                created_by_id__in=team_user_ids
            ).first()

            if not notification:
                return Response(
                    {
                        "success": False,
                        "message": "Notification not found.",
                        "errors": {
                            "detail": ["No notification matches the given query."]
                        },
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            if not notification.is_read:
                notification.is_read = True
                notification.save(update_fields=["is_read"])

            return Response(
                {
                    "success": True,
                    "message": "Notification marked as read successfully.",
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {
                    "success": False,
                    "message": "Something went wrong while updating notification.",
                    "errors": {
                        "detail": [str(e)]
                    },
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# product notification details

class ProductNotificationDetailView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]

    serializer_class = ProductNotificationDetaislsSerializer

    def get_queryset(self):

        user = self.request.user

        # =========================
        # TEAM ACCESS
        # =========================

        if user.role == RoleChoices.ADMIN:

            staff_ids = User.objects.filter(
                role=RoleChoices.STAFF,
                staff_invitation__invited_by=user
            ).values_list("id", flat=True)

            allowed_user_ids = list(staff_ids) + [user.id]

        elif user.role == RoleChoices.STAFF:

            admin = getattr(
                user.staff_invitation,
                "invited_by",
                None
            )

            allowed_user_ids = [user.id]

            if admin:
                allowed_user_ids.append(admin.id)

        else:
            allowed_user_ids = [user.id]

        # =========================
        # FILTER OWN NOTIFICATIONS ONLY
        # =========================

        return (
            ProductNotification.objects
            .select_related(
                "product",
                "product__category",
                "batch",
                "created_by",
            )
            .filter(
                created_by_id__in=allowed_user_ids
            )
        )

    def get_object(self):

        pk = self.kwargs.get("pk")

        return self.get_queryset().filter(pk=pk).first()

    def get(self, request, *args, **kwargs):

        try:

            notification = self.get_object()

            if not notification:
                return Response(
                    {
                        "success": False,
                        "message": "Notification not found.",
                        "errors": {
                            "detail": [
                                "No notification matches the given query."
                            ]
                        },
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            if not notification.is_read:

                notification.is_read = True

                notification.save(
                    update_fields=["is_read"]
                )

            serializer = self.get_serializer(notification)

            return Response(
                {
                    "success": True,
                    "message":
                        "Notification details fetched successfully.",
                    "data": serializer.data,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:

            return Response(
                {
                    "success": False,
                    "message":
                        "Something went wrong while fetching notification details.",
                    "errors": {
                        "detail": [str(e)]
                    },
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
