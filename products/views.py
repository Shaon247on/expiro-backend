
import logging
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import (
    ValidationError as DjangoValidationError,
)
from django.db import IntegrityError, transaction
from django.db.models import (
    Case,
    CharField,
    Count,
    DecimalField,
    ExpressionWrapper,
    F,
    OuterRef,
    Prefetch,
    Q,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import (
    Coalesce,
    ExtractIsoWeekDay,
)
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone

from rest_framework import generics, status
from rest_framework.exceptions import (
    MethodNotAllowed,
    NotFound,
    PermissionDenied,
    ValidationError,
)
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.parsers import (
    FormParser,
    JSONParser,
    MultiPartParser,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.enums import RoleChoices
from accounts.models import User
from accounts.serializers import StaffListSerializer

from common.pagination import CustomPagination
from common.permissions import IsAdminOnly

from subscriptions.models import Subscription

from products.models import (
    BatchStatusChoices,
    Product,
    ProductBatch,
    ProductCategory,
    ProductOpenProof,
    ProductStatusChoices,
    ProductUnitLabel,
    ProductUnitStatusChoices,
)

from products.permissions import (
    IsAdminOnly,
    IsStaffOrAdmin,
)

from products.serializers import (
    FoodSavingWeekdaySummarySerializer,
    OpenedProductDetailSerializer,
    OpenedProductListSerializer,
    ProductBatchCreateSerializer,
    ProductBatchDetailSerializer,
    ProductBatchListByBarcodeResponseSerializer,
    ProductBatchSerializer,
    ProductBatchUpdateSerializer,
    ProductCategoryListSerializer,
    ProductCategorySerializer,
    ProductDetailSerializer,
    ProductListSerializer,
    ProductOpenBatchOptionSerializer,
    ProductOpenProofSerializer,
    ProductScanOpenResponseSerializer,
    ProductScanSellResponseSerializer,
    ProductScanSerializer,
    ProductSerializer,
    ProductUnitLabelSerializer,
    ScanOpenSerializer,
    ScanSellProductSerializer,
)

from products.services import (
    create_unit_labels_for_batch,
    delete_batch,
    generate_batch_and_labels,
    get_product_unit_status_counts,
    mark_unit_removed,
    mark_unit_sold,
    open_product_by_barcode_and_batch_with_proof,
    open_unit_by_barcode,
    open_unit_by_barcode_with_proof,
    remove_batch,
    sell_product_by_barcode,
    update_batch_and_labels,
)

logger = logging.getLogger(__name__)

User = get_user_model()




# category create
class ProductCategoryListCreateView(generics.GenericAPIView):
    parser_classes = (MultiPartParser, FormParser, JSONParser)
    serializer_class = ProductCategoryListSerializer

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsStaffOrAdmin()]  
        return [IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user

        # 🔥 Super admin sees all
        invited_by = getattr(
            getattr(user, "staff_invitation", None),
            "invited_by",
            None
        )

        return ProductCategory.objects.filter(
            Q(created_by=user) | Q(created_by=invited_by)
        )

    def get(self, request):
        queryset = self.get_queryset().annotate(
            total_products=Count("products")
        ).order_by("name")

        search = request.query_params.get("search")
        if search:
            queryset = queryset.filter(name__icontains=search.strip())

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response({
                "message": "Categories fetched successfully.",
                "data": serializer.data,
            })

        serializer = self.get_serializer(queryset, many=True)
        return Response({
            "message": "Categories fetched successfully.",
            "data": serializer.data,
        })

    def post(self, request):
        try:
            serializer = ProductCategorySerializer(
                data=request.data,
                context={"request": request}
            )

            serializer.is_valid(raise_exception=True)

            serializer.save(created_by=request.user)

            return Response({
                "message": "Category created successfully.",
                "data": serializer.data,
            }, status=status.HTTP_201_CREATED)

        except Exception as e:
            return Response({
                "success": False,
                "message": "Something went wrong.",
                "errors": {
                    "detail": str(e)
                }
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)




# category delete and edit
class ProductCategoryDetailView(generics.GenericAPIView):
    parser_classes = (MultiPartParser, FormParser, JSONParser)
    serializer_class = ProductCategorySerializer

    def get_permissions(self):
        if self.request.method in ["PUT", "PATCH", "DELETE"]:
            return [IsAdminOnly()]
        return [IsAuthenticated()]

    def get_object(self, pk):
        user = self.request.user
        queryset = ProductCategory.objects.annotate(
            total_products=Count("products")
        )

        if getattr(user, "role", None) == RoleChoices.SUPER_ADMIN:
            return queryset.filter(pk=pk).first()

        return queryset.filter(pk=pk, created_by=user).first()

    def get(self, request, pk, *args, **kwargs):
        category = self.get_object(pk)
        if not category:
            return Response(
                {"message": "Category not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = self.get_serializer(category, context={"request": request})
        return Response(
            {
                "message": "Category fetched successfully.",
                "data": serializer.data,
            },
            status=status.HTTP_200_OK,
        )

    def put(self, request, pk, *args, **kwargs):
        category = self.get_object(pk)
        if not category:
            return Response(
                {"message": "Category not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = self.get_serializer(
            category,
            data=request.data,
            context={"request": request},
        )

        if not serializer.is_valid():
            return Response(
                {
                    "message": "Category update failed.",
                    "errors": serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            serializer.save()
            return Response(
                {
                    "message": "Category updated successfully.",
                    "data": serializer.data,
                },
                status=status.HTTP_200_OK,
            )
        except IntegrityError:
            return Response(
                {
                    "message": "A category with this name or slug already exists."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            return Response(
                {
                    "message": "Something went wrong while updating the category.",
                    "error": str(e),
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def patch(self, request, pk, *args, **kwargs):
        category = self.get_object(pk)
        if not category:
            return Response(
                {"message": "Category not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = self.get_serializer(
            category,
            data=request.data,
            partial=True,
            context={"request": request},
        )

        if not serializer.is_valid():
            return Response(
                {
                    "message": "Category partial update failed.",
                    "errors": serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            serializer.save()
            return Response(
                {
                    "message": "Category updated successfully.",
                    "data": serializer.data,
                },
                status=status.HTTP_200_OK,
            )
        except IntegrityError:
            return Response(
                {
                    "message": "A category with this name or slug already exists."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            return Response(
                {
                    "message": "Something went wrong while updating the category.",
                    "error": str(e),
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def delete(self, request, pk, *args, **kwargs):
        category = self.get_object(pk)
        if not category:
            return Response(
                {"message": "Category not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        total_products = getattr(category, "total_products", 0)

        if total_products > 0:
            return Response(
                {
                    "message": "Category cannot be deleted because products are linked to it.",
                    "total_products": total_products,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            category.delete()
            return Response(
                {"message": "Category deleted successfully."},
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response(
                {
                    "message": "Something went wrong while deleting the category.",
                    "error": str(e),
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )




# product scan views
class ProductScanView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        barcode = request.query_params.get("barcode", "").strip()

        if not barcode:
            return Response(
                {
                    "success": False,
                    "message": "Barcode query param is required."
                },
                status=400,
            )

        product = Product.objects.filter(
            barcode=barcode,
            is_deleted=False
        ).first()

        # ✅ FOUND
        if product:
            return Response(
                {
                    "success": True,
                    "type": "existing",
                    "message": "Product found.",
                    "product": ProductScanSerializer(product).data,
                },
                status=200,
            )

        # ❌ NOT FOUND
        return Response(
            {
                "success": True,
                "type": "new",
                "message": "Product not found. Please create.",
                "barcode": barcode,
            },
            status=200,
        )



# class ProductListCreateView(generics.GenericAPIView):
#     pagination_class = CustomPagination

#     def get_serializer_class(self):
#         if self.request.method == "POST":
#             return ProductSerializer
#         return ProductListSerializer

#     def get_permissions(self):
#         if self.request.method == "POST":
#             return [IsStaffOrAdmin()] 
#         return [IsAuthenticated()]

#     # def get_queryset(self):
#     #     search = (self.request.query_params.get("search") or "").strip()

#         # queryset = (
#         #     Product.objects.select_related("category", "created_by")
#         #     .prefetch_related("batches__unit_labels", "unit_labels")
#         #     .annotate(
#         #         total_unit_labels=Count("unit_labels", distinct=True),
#         #         batch_count=Count("batches", distinct=True),
#         #     )
#         #     .filter(
#         #     is_deleted=False,

#         #     created_by=self.request.user  # ✅ only creator can see
#         # )
#         # )
#     def get_queryset(self):
#         search = (self.request.query_params.get("search") or "").strip()

#         user = self.request.user

#         # =====================================
#         # TEAM IDS
#         # =====================================

#         team_user_ids = set()

#         # =========================
#         # ADMIN
#         # =========================

#         if user.role == RoleChoices.ADMIN:

#             # own products
#             team_user_ids.add(user.id)

#             # invited staffs products
#             invited_staff_ids = User.objects.filter(
#                 role=RoleChoices.STAFF,
#                 staff_invitation__invited_by=user
#             ).values_list("id", flat=True)

#             team_user_ids.update(invited_staff_ids)

#         # =========================
#         # STAFF
#         # =========================

#         elif user.role == RoleChoices.STAFF:

#             # own products
#             team_user_ids.add(user.id)

#             # inviter admin products
#             invitation = getattr(user, "staff_invitation", None)

#             if invitation and invitation.invited_by:
#                 team_user_ids.add(invitation.invited_by.id)

#         # =========================
#         # OTHERS
#         # =========================

#         else:
#             team_user_ids.add(user.id)

#         queryset = (
#             Product.objects
#             .select_related("category", "created_by")
#             .prefetch_related(
#                 "batches__unit_labels",
#                 "unit_labels"
#             )
#             .annotate(
#                 total_unit_labels=Count("unit_labels", distinct=True),
#                 batch_count=Count("batches", distinct=True),
#             )
#             .filter(
#                 is_deleted=False,
#                 created_by_id__in=team_user_ids
#             )
#             .distinct()
#             .order_by("-created_at")
#         )

#         if search:
#             queryset = queryset.filter(
#                 Q(name__icontains=search)
#                 | Q(barcode__icontains=search)
#                 | Q(category__name__icontains=search)
#                 | Q(description__icontains=search)
#                 | Q(created_by__name__icontains=search)
#                 | Q(created_by__email__icontains=search)
#                 | Q(created_by__phone__icontains=search)
#             )

#         return queryset


#     def get(self, request):
#         try:
#             queryset = self.get_queryset()

#             # pagination
#             page = self.paginate_queryset(queryset)
#             if page is not None:
#                 serializer = self.get_serializer(
#                     page,
#                     many=True,
#                     context={"request": request}
#                 )

#                 paginator = self.paginator
#                 paginator.message = "Product list fetched successfully."
#                 return paginator.get_paginated_response(serializer.data)

#             serializer = self.get_serializer(
#                 queryset,
#                 many=True,
#                 context={"request": request}
#             )

#             return Response(
#                 {
#                     "success": True,
#                     "message": "Product list fetched successfully.",
#                     "data": serializer.data,
#                 },
#                 status=status.HTTP_200_OK,
#             )

#         except DjangoValidationError as e:
#             return Response(
#                 {
#                     "success": False,
#                     "message": "Validation failed while fetching product list.",
#                     "errors": e.message_dict if hasattr(e, "message_dict") else {"detail": e.messages},
#                 },
#                 status=status.HTTP_400_BAD_REQUEST,
#             )

#         except Exception as e:
#             return Response(
#                 {
#                     "success": False,
#                     "message": "Failed to fetch product list.",
#                     "errors": {"detail": [str(e)]},
#                 },
#                 status=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             )

#     @transaction.atomic
#     def post(self, request):
#         data = request.data.copy()
#         barcode = (data.get("barcode") or "").strip().upper()

#         if not barcode:
#             return Response(
#                 {
#                     "success": False,
#                     "message": "Barcode is required.",
#                     "errors": {"barcode": ["This field is required."]},
#                 },
#                 status=status.HTTP_400_BAD_REQUEST,
#             )

#         data["barcode"] = barcode

#         batch_serializer = ProductBatchCreateSerializer(
#             data=data,
#             context={"request": request}
#         )
#         if not batch_serializer.is_valid():
#             return Response(
#                 {
#                     "success": False,
#                     "message": "Batch validation failed.",
#                     "errors": batch_serializer.errors,
#                 },
#                 status=status.HTTP_400_BAD_REQUEST,
#             )

#         batch_data = batch_serializer.validated_data
#         quantity = batch_data["quantity"]
#         price = batch_data["price"]

#         try:
#             existing_product = Product.objects.filter(
#                 barcode__iexact=barcode,
#                 is_deleted=False
#             ).first()

#             if existing_product:
#                 batch = ProductBatch.objects.create(
#                     product=existing_product,
#                     received_quantity=quantity,
#                     available_quantity=quantity,
#                     purchase_date=batch_data["purchase_date"],
#                     expiry_date=batch_data["expiry_date"],
#                     unit_price=price,
#                 )

#                 create_unit_labels_for_batch(
#                     product=existing_product,
#                     batch=batch,
#                     quantity=quantity,
#                 )

#                 existing_product.refresh_from_db()

#                 return Response(
#                     {
#                         "success": True,
#                         "type": "batch_created",
#                         "message": "Batch created successfully for existing product.",
#                         "data": ProductSerializer(
#                             existing_product,
#                             context={"request": request}
#                         ).data,
#                     },
#                     status=status.HTTP_201_CREATED,
#                 )

#             product_serializer = self.get_serializer(
#                 data=data,
#                 context={"request": request}
#             )
#             if not product_serializer.is_valid():
#                 return Response(
#                     {
#                         "success": False,
#                         "message": "Product creation failed.",
#                         "errors": product_serializer.errors,
#                     },
#                     status=status.HTTP_400_BAD_REQUEST,
#                 )

#             product = product_serializer.save(created_by=request.user)

#             batch = ProductBatch.objects.create(
#                 product=product,
#                 received_quantity=quantity,
#                 available_quantity=quantity,
#                 purchase_date=batch_data["purchase_date"],
#                 expiry_date=batch_data["expiry_date"],
#                 unit_price=price,
#             )

#             create_unit_labels_for_batch(
#                 product=product,
#                 batch=batch,
#                 quantity=quantity,
#             )

#             product.refresh_from_db()

#             return Response(
#                 {
#                     "success": True,
#                     "type": "product_created",
#                     "message": "Product and batch created successfully.",
#                     "data": ProductSerializer(
#                         product,
#                         context={"request": request}
#                     ).data,
#                 },
#                 status=status.HTTP_201_CREATED,
#             )

#         except DjangoValidationError as e:
#             return Response(
#                 {
#                     "success": False,
#                     "message": "Validation failed.",
#                     "errors": e.message_dict if hasattr(e, "message_dict") else {"detail": e.messages},
#                 },
#                 status=status.HTTP_400_BAD_REQUEST,
#             )
#         except Exception as e:
#             return Response(
#                 {
#                     "success": False,
#                     "message": "Something went wrong while processing the product.",
#                     "errors": {"detail": [str(e)]},
#                 },
#                 status=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             )
#     # @transaction.atomic
#     # def post(self, request):
#     #     data = request.data.copy()
#     #     barcode = (data.get("barcode") or "").strip().upper()

#     #     if not barcode:
#     #         return Response(
#     #             {
#     #                 "success": False,
#     #                 "message": "Barcode is required.",
#     #                 "errors": {"barcode": ["This field is required."]},
#     #             },
#     #             status=status.HTTP_400_BAD_REQUEST,
#     #         )

#     #     data["barcode"] = barcode

#     #     batch_serializer = ProductBatchCreateSerializer(
#     #         data=data,
#     #         context={"request": request}
#     #     )

#     #     if not batch_serializer.is_valid():
#     #         return Response(
#     #             {
#     #                 "success": False,
#     #                 "message": "Batch validation failed.",
#     #                 "errors": batch_serializer.errors,
#     #             },
#     #             status=status.HTTP_400_BAD_REQUEST,
#     #         )

#     #     batch_data = batch_serializer.validated_data
#     #     quantity = batch_data["quantity"]
#     #     price = batch_data["price"]

#     #     # ✅ flags from request (DO NOT change response structure)
#     #     track_open = bool(data.get("track_open_expiry_days", False))
#     #     labels_confirmed = bool(data.get("labels_print_confirmed", False))

#     #     try:
#     #         existing_product = Product.objects.filter(
#     #             barcode__iexact=barcode,
#     #             is_deleted=False
#     #         ).first()

#     #         if existing_product:
#     #             batch = ProductBatch.objects.create(
#     #                 product=existing_product,
#     #                 received_quantity=quantity,
#     #                 available_quantity=quantity,
#     #                 purchase_date=batch_data["purchase_date"],
#     #                 expiry_date=batch_data["expiry_date"],
#     #                 unit_price=price,
#     #             )

#     #             # ✅ ONLY create unit labels if BOTH flags are true
#     #             if track_open and labels_confirmed:
#     #                 create_unit_labels_for_batch(
#     #                     product=existing_product,
#     #                     batch=batch,
#     #                     quantity=quantity,
#     #                 )

#     #             existing_product.refresh_from_db()

#     #             return Response(
#     #                 {
#     #                     "success": True,
#     #                     "type": "batch_created",
#     #                     "message": "Batch created successfully for existing product.",
#     #                     "data": ProductSerializer(
#     #                         existing_product,
#     #                         context={"request": request}
#     #                     ).data,
#     #                 },
#     #                 status=status.HTTP_201_CREATED,
#     #             )

#     #         product_serializer = self.get_serializer(
#     #             data=data,
#     #             context={"request": request}
#     #         )

#     #         if not product_serializer.is_valid():
#     #             return Response(
#     #                 {
#     #                     "success": False,
#     #                     "message": "Product creation failed.",
#     #                     "errors": product_serializer.errors,
#     #                 },
#     #                 status=status.HTTP_400_BAD_REQUEST,
#     #             )

#     #         product = product_serializer.save(created_by=request.user)

#     #         batch = ProductBatch.objects.create(
#     #             product=product,
#     #             received_quantity=quantity,
#     #             available_quantity=quantity,
#     #             purchase_date=batch_data["purchase_date"],
#     #             expiry_date=batch_data["expiry_date"],
#     #             unit_price=price,
#     #         )

#     #         # ✅ ONLY create unit labels if BOTH flags are true
#     #         if track_open and labels_confirmed:
#     #             create_unit_labels_for_batch(
#     #                 product=product,
#     #                 batch=batch,
#     #                 quantity=quantity,
#     #             )

#     #         product.refresh_from_db()

#     #         return Response(
#     #             {
#     #                 "success": True,
#     #                 "type": "product_created",
#     #                 "message": "Product and batch created successfully.",
#     #                 "data": ProductSerializer(
#     #                     product,
#     #                     context={"request": request}
#     #                 ).data,
#     #             },
#     #             status=status.HTTP_201_CREATED,
#     #         )

#     #     except DjangoValidationError as e:
#     #         return Response(
#     #             {
#     #                 "success": False,
#     #                 "message": "Validation failed.",
#     #                 "errors": e.message_dict if hasattr(e, "message_dict") else {"detail": e.messages},
#     #             },
#     #             status=status.HTTP_400_BAD_REQUEST,
#     #         )

#     #     except Exception as e:
#     #         return Response(
#     #             {
#     #                 "success": False,
#     #                 "message": "Something went wrong while processing the product.",
#     #                 "errors": {"detail": [str(e)]},
#     #             },
#     #             status=status.HTTP_500_INTERNAL_SERVER_ERROR,
#     #         )

class ProductListCreateView(generics.GenericAPIView):
    pagination_class = CustomPagination

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ProductSerializer
        return ProductListSerializer

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsStaffOrAdmin()]
        return [IsStaffOrAdmin()]
    def get_queryset(self):

        search = (self.request.query_params.get("search") or "").strip()

        user = self.request.user

        # =====================================
        # TEAM IDS
        # =====================================

        team_user_ids = [user.id]

        # =====================================
        # ADMIN
        # =====================================

        if user.role == RoleChoices.ADMIN:

            invited_staff_ids = User.objects.filter(
                role=RoleChoices.STAFF,
                is_active=True,
                staff_invitation__invited_by=user,
                staff_invitation__accepted_at__isnull=False,
            ).values_list("id", flat=True)

            team_user_ids.extend(list(invited_staff_ids))

        # =====================================
        # STAFF
        # =====================================

        elif user.role == RoleChoices.STAFF:

            invitation = getattr(user, "staff_invitation", None)

            if (
                invitation
                and invitation.invited_by
                and invitation.accepted_at
            ):
                team_user_ids.append(invitation.invited_by.id)

        # =====================================
        # QUERYSET
        # =====================================

        queryset = (
            Product.objects
            .select_related("category", "created_by")
            .prefetch_related(
                "batches__unit_labels",
                "unit_labels"
            )
            .annotate(
                total_unit_labels=Count(
                    "unit_labels",
                    filter=Q(
                        unit_labels__status=ProductUnitStatusChoices.AVAILABLE
                    ),
                    distinct=True,
                ),
                batch_count=Count("batches", distinct=True),
            )
            .filter(
                is_deleted=False,
                created_by_id__in=team_user_ids
            )
            .distinct()
            .order_by("-created_at")
        )

        # =====================================
        # SEARCH
        # =====================================

        if search:
            queryset = queryset.filter(
                Q(name__icontains=search)
                | Q(barcode__icontains=search)
                | Q(category__name__icontains=search)
                | Q(description__icontains=search)
                | Q(created_by__name__icontains=search)
                | Q(created_by__email__icontains=search)
                | Q(created_by__phone__icontains=search)
            )

        return queryset
    def get(self, request):
        try:
            queryset = self.get_queryset()

            # pagination
            page = self.paginate_queryset(queryset)

            if page is not None:
                serializer = self.get_serializer(
                    page,
                    many=True,
                    context={"request": request}
                )

                paginator = self.paginator
                paginator.message = "Product list fetched successfully."

                return paginator.get_paginated_response(serializer.data)

            serializer = self.get_serializer(
                queryset,
                many=True,
                context={"request": request}
            )

            return Response(
                {
                    "success": True,
                    "message": "Product list fetched successfully.",
                    "data": serializer.data,
                },
                status=status.HTTP_200_OK,
            )

        except DjangoValidationError as e:
            return Response(
                {
                    "success": False,
                    "message": "Validation failed while fetching product list.",
                    "errors": (
                        e.message_dict
                        if hasattr(e, "message_dict")
                        else {"detail": e.messages}
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        except Exception as e:
            return Response(
                {
                    "success": False,
                    "message": "Failed to fetch product list.",
                    "errors": {"detail": [str(e)]},
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @transaction.atomic
    def post(self, request):
        data = request.data.copy()

        barcode = (data.get("barcode") or "").strip().upper()

        if not barcode:
            return Response(
                {
                    "success": False,
                    "message": "Barcode is required.",
                    "errors": {
                        "barcode": ["This field is required."]
                    },
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        data["barcode"] = barcode

        batch_serializer = ProductBatchCreateSerializer(
            data=data,
            context={"request": request}
        )

        if not batch_serializer.is_valid():
            return Response(
                {
                    "success": False,
                    "message": "Batch validation failed.",
                    "errors": batch_serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        batch_data = batch_serializer.validated_data

        quantity = batch_data["quantity"]
        price = batch_data["price"]

        try:

            # =====================================
            # EXISTING PRODUCT
            # =====================================

            existing_product = Product.objects.filter(
                barcode__iexact=barcode,
                is_deleted=False
            ).first()

            if existing_product:

                batch = ProductBatch.objects.create(
                    product=existing_product,
                    received_quantity=quantity,
                    available_quantity=quantity,
                    purchase_date=batch_data["purchase_date"],
                    expiry_date=batch_data["expiry_date"],
                    unit_price=price,
                )

                create_unit_labels_for_batch(
                    product=existing_product,
                    batch=batch,
                    quantity=quantity,
                )

                existing_product.refresh_from_db()

                return Response(
                    {
                        "success": True,
                        "type": "batch_created",
                        "message": "Batch created successfully for existing product.",
                        "data": ProductSerializer(
                            existing_product,
                            context={"request": request}
                        ).data,
                    },
                    status=status.HTTP_201_CREATED,
                )

            # =====================================
            # CREATE PRODUCT
            # =====================================

            product_serializer = self.get_serializer(
                data=data,
                context={"request": request}
            )

            if not product_serializer.is_valid():
                return Response(
                    {
                        "success": False,
                        "message": "Product creation failed.",
                        "errors": product_serializer.errors,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            product = product_serializer.save(
                created_by=request.user
            )

            batch = ProductBatch.objects.create(
                product=product,
                received_quantity=quantity,
                available_quantity=quantity,
                purchase_date=batch_data["purchase_date"],
                expiry_date=batch_data["expiry_date"],
                unit_price=price,
            )

            create_unit_labels_for_batch(
                product=product,
                batch=batch,
                quantity=quantity,
            )

            product.refresh_from_db()

            return Response(
                {
                    "success": True,
                    "type": "product_created",
                    "message": "Product and batch created successfully.",
                    "data": ProductSerializer(
                        product,
                        context={"request": request}
                    ).data,
                },
                status=status.HTTP_201_CREATED,
            )

        except DjangoValidationError as e:
            return Response(
                {
                    "success": False,
                    "message": "Validation failed.",
                    "errors": (
                        e.message_dict
                        if hasattr(e, "message_dict")
                        else {"detail": e.messages}
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        except Exception as e:
            return Response(
                {
                    "success": False,
                    "message": "Something went wrong while processing the product.",
                    "errors": {"detail": [str(e)]},
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

            


class ProductDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAuthenticated]
    lookup_field = "pk"

    def get_serializer_class(self):
        if self.request.method in ["PATCH", "PUT"]:
            return ProductSerializer

        return ProductDetailSerializer

    def get_queryset(self):
        return (
            Product.objects
            .select_related("category", "created_by")
            .prefetch_related(
                Prefetch(
                    "batches",
                    queryset=ProductBatch.objects.prefetch_related(
                        "unit_labels"
                    )
                ),
                "unit_labels",
            )
            .annotate(
                total_unit_labels=Count(
                    "unit_labels",
                    distinct=True
                ),
            )
            .filter(is_deleted=False)
        )

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()

        serializer = ProductDetailSerializer(
            instance,
            context={"request": request}
        )

        return Response(
            {
                "message": "Product fetched successfully.",
                "data": serializer.data,
            },
            status=status.HTTP_200_OK,
        )

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()

        serializer = ProductSerializer(
            instance,
            data=request.data,
            partial=True,
            context={"request": request},
        )

        serializer.is_valid(raise_exception=True)

        try:
            product = serializer.save()

        except DjangoValidationError as e:
            return Response(
                {
                    "message": "Validation failed.",
                    "errors": (
                        e.message_dict
                        if hasattr(e, "message_dict")
                        else e.messages
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "message": "Product updated successfully.",
                "data": ProductDetailSerializer(
                    product,
                    context={"request": request}
                ).data,
            },
            status=status.HTTP_200_OK,
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()

        instance.is_deleted = True
        instance.status = "removed"

        instance.save(
            update_fields=[
                "is_deleted",
                "status",
                "updated_at",
            ]
        )

        return Response(
            {
                "message": "Product removed successfully."
            },
            status=status.HTTP_200_OK,
        )





class ProductBatchListCreateView(generics.ListCreateAPIView):
    serializer_class = ProductBatchSerializer

    def get_product(self):
        return get_object_or_404(Product, id=self.kwargs["product_id"], is_deleted=False)

    def get_queryset(self):
        product = self.get_product()
        return product.batches.prefetch_related("unit_labels").all().order_by("-created_at")

    def create(self, request, *args, **kwargs):
        product = self.get_product()

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            with transaction.atomic():
                batch = ProductBatch.objects.create(
                    product=product,
                    received_quantity=serializer.validated_data["received_quantity"],
                    available_quantity=serializer.validated_data["received_quantity"],
                    purchase_date=serializer.validated_data["purchase_date"],
                    expiry_date=serializer.validated_data["expiry_date"],
                    unit_price=serializer.validated_data["unit_price"],
                )

                # create labels for this batch
                created_labels = create_unit_labels_for_batch(
                    product=product,
                    batch=batch,
                    quantity=serializer.validated_data["received_quantity"],
                )

                batch.refresh_from_db()
                product.refresh_from_db()

            return Response(
                {
                    "message": "Batch created successfully.",
                    "data": ProductSerializer(product, context={"request": request}).data,
                },
                status=status.HTTP_201_CREATED,
            )

        except Exception as e:
            return Response(
                {
                    "message": "Batch creation failed.",
                    "errors": {"detail": [str(e)]},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

            

# batch list
class ProductBatchListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ProductBatchSerializer

    def get_queryset(self):
        queryset = (
            ProductBatch.objects
            .select_related("product", "product__category", "product__created_by")
            .filter(product__is_deleted=False)
            .order_by("-created_at")
        )

        user = self.request.user
        if getattr(user, "role", None) == RoleChoices.ADMIN:
            queryset = queryset.filter(
                Q(product__created_by=user) | Q(product__created_by__isnull=True)
            )

        product_id = self.request.query_params.get("product_id")
        if product_id:
            queryset = queryset.filter(product_id=product_id)

        return queryset

def format_django_validation_error(e):
    return e.message_dict if hasattr(e, "message_dict") else {
        "detail": e.messages if hasattr(e, "messages") else [str(e)]
    }





# product batch edit and remove
class ProductBatchDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAuthenticated]
    lookup_field = "pk"
    http_method_names = ["get", "patch", "delete"]

    def handle_exception(self, exc):
        if isinstance(exc, Http404) or isinstance(exc, NotFound):
            return Response(
                {
                    "success": False,
                    "message": "Batch not found.",
                    "errors": {
                        "detail": ["No batch matches the given query."]
                    },
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        if isinstance(exc, MethodNotAllowed):
            return Response(
                {
                    "success": False,
                    "message": f"{self.request.method} method is not allowed. Use PATCH instead.",
                    "errors": {
                        "detail": [f'Method "{self.request.method}" not allowed.']
                    },
                },
                status=status.HTTP_405_METHOD_NOT_ALLOWED,
            )

        if isinstance(exc, PermissionDenied):
            return Response(
                {
                    "success": False,
                    "message": "You do not have permission to perform this action.",
                    "errors": {
                        "detail": ["Permission denied."]
                    },
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        if isinstance(exc, ValidationError):
            return Response(
                {
                    "success": False,
                    "message": "Batch update failed.",
                    "errors": exc.detail,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "success": False,
                "message": "Something went wrong.",
                "errors": {
                    "detail": [str(exc)]
                },
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    def get_serializer_class(self):
        if self.request.method == "PATCH":
            return ProductBatchUpdateSerializer
        return ProductBatchDetailSerializer

    def get_queryset(self):
        queryset = (
            ProductBatch.objects
            .select_related("product", "product__category", "product__created_by")
            .prefetch_related("unit_labels")
            .filter(product__is_deleted=False)
        )

        user = self.request.user
        if getattr(user, "role", None) == RoleChoices.ADMIN:
            queryset = queryset.filter(
                Q(product__created_by=user) | Q(product__created_by__isnull=True)
            )

        return queryset

    def put(self, request, *args, **kwargs):
        return Response(
            {
                "success": False,
                "message": "PUT method is not allowed. Use PATCH instead.",
                "errors": {
                    "detail": ['Method "PUT" not allowed.']
                },
            },
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = ProductBatchDetailSerializer(instance, context={"request": request})
        return Response(
            {
                "success": True,
                "message": "Batch fetched successfully.",
                "data": serializer.data,
            },
            status=status.HTTP_200_OK,
        )

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()

        incoming_status = request.data.get("status")
        if incoming_status == BatchStatusChoices.REMOVED:
            try:
                batch = remove_batch(instance)
                return Response(
                    {
                        "success": True,
                        "message": "Batch removed successfully.",
                        "data": ProductBatchDetailSerializer(batch, context={"request": request}).data,
                    },
                    status=status.HTTP_200_OK,
                )
            except DjangoValidationError as e:
                return Response(
                    {
                        "success": False,
                        "message": "Batch remove failed.",
                        "errors": e.message_dict if hasattr(e, "message_dict") else {
                            "detail": e.messages if hasattr(e, "messages") else [str(e)]
                        },
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            except Exception as e:
                return Response(
                    {
                        "success": False,
                        "message": "Something went wrong while removing the batch.",
                        "errors": {
                            "detail": [str(e)]
                        },
                    },
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )

        serializer = ProductBatchUpdateSerializer(
            instance,
            data=request.data,
            partial=True,
            context={"request": request},
        )

        if not serializer.is_valid():
            return Response(
                {
                    "success": False,
                    "message": "Batch update failed.",
                    "errors": serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            batch = update_batch_and_labels(instance, serializer.validated_data)
            return Response(
                {
                    "success": True,
                    "message": "Batch updated successfully.",
                    "data": ProductBatchDetailSerializer(batch, context={"request": request}).data,
                },
                status=status.HTTP_200_OK,
            )
        except DjangoValidationError as e:
            return Response(
                {
                    "success": False,
                    "message": "Batch update failed.",
                    "errors": e.message_dict if hasattr(e, "message_dict") else {
                        "detail": e.messages if hasattr(e, "messages") else [str(e)]
                    },
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            return Response(
                {
                    "success": False,
                    "message": "Something went wrong while updating the batch.",
                    "errors": {
                        "detail": [str(e)]
                    },
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()

        try:
            delete_batch(instance)
            return Response(
                {
                    "success": True,
                    "message": "Batch deleted successfully.",
                },
                status=status.HTTP_200_OK,
            )
        except DjangoValidationError as e:
            return Response(
                {
                    "success": False,
                    "message": "Batch delete failed.",
                    "errors": e.message_dict if hasattr(e, "message_dict") else {
                        "detail": e.messages if hasattr(e, "messages") else [str(e)]
                    },
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            return Response(
                {
                    "success": False,
                    "message": "Something went wrong while deleting the batch.",
                    "errors": {
                        "detail": [str(e)]
                    },
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )



# batch get by barcode
class ProductBatchGetByBarcodeView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ProductBatchListByBarcodeResponseSerializer
    lookup_url_kwarg = "barcode"

    def get_queryset(self):
        return (
            Product.objects.select_related("category", "created_by")
            .prefetch_related(
                Prefetch(
                    "batches",
                    queryset=ProductBatch.objects.order_by("expiry_date", "created_at"),
                )
            )
            .filter(is_deleted=False)
        )

    def get(self, request, *args, **kwargs):
        barcode = (kwargs.get(self.lookup_url_kwarg) or "").strip()

        if not barcode:
            return Response(
                {
                    "success": False,
                    "message": "Barcode is required.",
                    "errors": {
                        "barcode": ["This field is required."]
                    },
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            product = self.get_queryset().filter(barcode=barcode).first()

            if not product:
                return Response(
                    {
                        "success": False,
                        "message": "Product not found.",
                        "errors": {
                            "barcode": ["No product found for this barcode."]
                        },
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            serializer = self.get_serializer(product, context={"request": request})

            return Response(
                {
                    "success": True,
                    "message": "Product batches fetched successfully.",
                    "data": serializer.data,
                },
                status=status.HTTP_200_OK,
            )

        except Exception:
            logger.exception("Failed to fetch batches for barcode=%s", barcode)
            return Response(
                {
                    "success": False,
                    "message": "Something went wrong while fetching batches.",
                    "errors": {
                        "detail": ["Internal server error."]
                    },
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )





class ProductUnitScanOpenView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        # scanner sends UNIT barcode
        unique_barcode = (request.data.get("unique_barcode") or "").strip()

        if not unique_barcode:
            return Response(
                {
                    "success": False,
                    "message": "Scan failed.",
                    "errors": {
                        "unique_barcode": ["This field is required."]
                    },
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            # 1) find scanned unit
            unit = (
                ProductUnitLabel.objects
                .select_related("product", "batch", "product__category")
                .filter(
                    unique_barcode__iexact=unique_barcode,
                    product__is_deleted=False,
                )
                .first()
            )

            if not unit:
                return Response(
                    {
                        "success": False,
                        "message": "Product unit not found.",
                        "errors": {
                            "unique_barcode": ["No product unit found for this barcode."]
                        },
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            # 2) prevent invalid unit states
            if unit.status in [
                ProductUnitStatusChoices.SOLD,
                ProductUnitStatusChoices.REMOVED,
                ProductUnitStatusChoices.EXPIRED,
            ]:
                return Response(
                    {
                        "success": False,
                        "message": "This unit cannot be opened.",
                        "errors": {
                            "unique_barcode": [
                                f"This unit is {unit.status} and cannot be opened."
                            ]
                        },
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # 3) fetch product and only openable batches
            product = (
                Product.objects.select_related("category")
                .prefetch_related(
                    Prefetch(
                        "batches",
                        queryset=ProductBatch.objects.filter(
                            available_quantity__gt=0,
                            status__in=[
                                BatchStatusChoices.AVAILABLE,
                                BatchStatusChoices.OPENED,
                            ],
                        ).order_by("expiry_date", "created_at"),
                    )
                )
                .filter(id=unit.product_id, is_deleted=False)
                .first()
            )

            if not product:
                return Response(
                    {
                        "success": False,
                        "message": "Product not found.",
                        "errors": {
                            "unique_barcode": ["No active product found for this unit barcode."]
                        },
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            serializer = ProductScanOpenResponseSerializer(
                product,
                context={"request": request}
            )

            return Response(
                {
                    "success": True,
                    "message": "Available batches fetched successfully.",
                    "data": {
                        **serializer.data,
                        "scanned_unit": {
                            "id": str(unit.id),
                            "unit_number": unit.unit_number,
                            "unique_barcode": unit.unique_barcode,
                            "status": unit.status,
                            "opened_at": unit.opened_at,
                            "opened_expiry_date": unit.opened_expiry_date,
                            "sold_at": unit.sold_at,
                            "removed_at": unit.removed_at,
                            "created_at": unit.created_at,
                            "batch_id": str(unit.batch_id) if unit.batch_id else None,
                            "product_id": str(unit.product_id) if unit.product_id else None,
                        },
                    },
                },
                status=status.HTTP_200_OK,
            )

        except Exception:
            logger.exception(
                "Failed to scan product unit for open unique_barcode=%s",
                unique_barcode
            )
            return Response(
                {
                    "success": False,
                    "message": "Something went wrong while scanning product unit barcode.",
                    "errors": {
                        "detail": ["Internal server error."]
                    },
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
     
            )



# select batch
class ProductScanOpenFromBatchView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request):
        try:
            serializer = ScanOpenSerializer(
                data=request.data,
                context={"request": request},
            )

            if not serializer.is_valid():
                return Response(
                    {
                        "success": False,
                        "message": "Scan open failed.",
                        "errors": serializer.errors,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            validated_data = serializer.validated_data

            unique_barcode = validated_data.get("unique_barcode")
            proof_image = validated_data.get("proof_image")

            if not unique_barcode:
                return Response(
                    {
                        "success": False,
                        "message": "Scan open failed.",
                        "errors": {
                            "unique_barcode": ["Unique barcode is required."]
                        },
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            result = open_unit_by_barcode_with_proof(
                barcode=unique_barcode,
                user=request.user,
                proof_image=proof_image,
            )

            unit, proof = result

            return Response(
                {
                    "success": True,
                    "message": "Product unit opened successfully.",
                    "data": {
                        "product_id": str(unit.product.id),
                        "product_name": unit.product.name,
                        "product_barcode": unit.product.barcode,
                        "batch": ProductBatchSerializer(
                            unit.batch,
                            context={"request": request},
                        ).data if unit.batch else None,
                        "opened_unit": ProductUnitLabelSerializer(
                            unit,
                            context={"request": request},
                        ).data,
                        "proof": ProductOpenProofSerializer(
                            proof,
                            context={"request": request},
                        ).data if proof else None,
                    },
                },
                status=status.HTTP_200_OK,
            )

        except DjangoValidationError as e:
            return Response(
                {
                    "success": False,
                    "message": "Scan open failed.",
                    "errors": e.message_dict if hasattr(e, "message_dict") else {"detail": e.messages},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        except Exception as e:
            import traceback
            traceback.print_exc()
            return Response(
                {
                    "success": False,
                    "message": "Something went wrong while opening product.",
                    "errors": {
                        "detail": [str(e)],
                        "type": [e.__class__.__name__],
                    },
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# # unit list



# open product details
class OpenedProductDetailView(generics.RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = OpenedProductDetailSerializer
    lookup_field = "pk"

    def get_queryset(self):
        user = self.request.user

        queryset = (
            Product.objects
            .select_related("category", "created_by")
            .prefetch_related("unit_labels__batch", "batches", "open_proofs__opened_by")
            .filter(
                is_deleted=False,
                unit_labels__status="opened",
            )
            .distinct()
        )

        if user.role == RoleChoices.SUPER_ADMIN:
            return queryset

        if user.role == RoleChoices.ADMIN:
            return queryset.filter(
                Q(created_by=user) | Q(created_by__isnull=True)
            ).distinct()

        if user.role == RoleChoices.STAFF:
            return queryset.filter(unit_labels__status="opened").distinct()

        return queryset.none()

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance)

        return Response(
            {
                "message": "Opened product details fetched successfully.",
                "data": serializer.data,
            },
            status=status.HTTP_200_OK,
        )




class ProductOpenProofListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ProductOpenProofSerializer
    pagination_class = CustomPagination
    filter_backends = [SearchFilter, OrderingFilter]

    search_fields = [
        "scanned_barcode",
        "product__name",
        "product__category__name",
        "opened_by__name",
        "unit__unique_barcode",
        "unit__batch__batch_code",
    ]

    ordering_fields = ["created_at", "opened_at"]
    ordering = ["-created_at"]

    def get_queryset(self):
        user = self.request.user
        today = timezone.localdate()
        tomorrow = today + timedelta(days=1)
        third_day = today + timedelta(days=3)

        queryset = (
            ProductOpenProof.objects.select_related(
                "unit",
                "unit__batch",
                "product",
                "product__category",
                "opened_by",
                "product__created_by",
            )
            .annotate(
                effective_expiry_date=Coalesce(
                    "unit__opened_expiry_date",
                    "unit__batch__expiry_date",
                    "product__expiry_date",
                )
            )
            .annotate(
                item_status=Case(
                    When(
                        Q(product__is_deleted=True)
                        | Q(product__status="removed")
                        | Q(effective_expiry_date__lt=today),
                        then=Value("remove_item"),
                    ),
                    When(effective_expiry_date__lte=tomorrow, then=Value("urgent")),
                    When(effective_expiry_date__lte=third_day, then=Value("expiring_soon")),
                    default=Value("open_item"),
                    output_field=CharField(),
                )
            )
            .order_by("-created_at")
        )

        if user.role == RoleChoices.SUPER_ADMIN:
            pass
        elif user.role == RoleChoices.ADMIN:
            queryset = queryset.filter(
                Q(product__created_by=user) | Q(product__created_by__isnull=True)
            )
        elif user.role == RoleChoices.STAFF:
            queryset = queryset.filter(
                Q(opened_by=user) | Q(opened_by__isnull=True)
            )
        else:
            return ProductOpenProof.objects.none()

        barcode = self.request.query_params.get("barcode")
        product_id = self.request.query_params.get("product")
        unit_id = self.request.query_params.get("unit")
        status_param = self.request.query_params.get("status")

        if barcode:
            queryset = queryset.filter(scanned_barcode__icontains=barcode.strip())

        if product_id:
            queryset = queryset.filter(product_id=product_id)

        if unit_id:
            queryset = queryset.filter(unit_id=unit_id)

        if status_param:
            status_alias_map = {
                "removed": "remove_item",
                "remove": "remove_item",
                "remove_item": "remove_item",
                "open": "open_item",
                "open_item": "open_item",
                "urgent": "urgent",
                "expiring_soon": "expiring_soon",
            }

            requested_statuses = {
                status_alias_map.get(item.strip().lower())
                for item in status_param.split(",")
                if item.strip()
            }

            valid_statuses = {s for s in requested_statuses if s is not None}

            if valid_statuses:
                queryset = queryset.filter(item_status__in=valid_statuses)
            else:
                queryset = queryset.none()

        return queryset



# unit list

class OpenedProductListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = OpenedProductListSerializer
    pagination_class = CustomPagination

    def get_queryset(self):
        user = self.request.user
        status_param = self.request.query_params.get("status")

        allowed_statuses = [
            ProductUnitStatusChoices.OPENED,
            ProductUnitStatusChoices.SOLD,
            ProductUnitStatusChoices.REMOVED,
            ProductUnitStatusChoices.EXPIRED,
        ]

        unit_status = (
            status_param
            if status_param in allowed_statuses
            else ProductUnitStatusChoices.OPENED
        )

        queryset = (
            Product.objects
            .select_related("category", "created_by")
            .prefetch_related(
                Prefetch(
                    "unit_labels",
                    queryset=ProductUnitLabel.objects.filter(
                        status=unit_status
                    ).select_related("batch").prefetch_related("open_proofs")
                ),
                "batches",
                "open_proofs__opened_by",
            )
            .filter(
                is_deleted=False,
                unit_labels__status=unit_status,
            )
            .distinct()
            .order_by("-updated_at")
        )

        if user.role == "super_admin":
            pass
        elif user.role == "admin":
            queryset = queryset.filter(
                Q(created_by=user) | Q(created_by__isnull=True)
            ).distinct()
        elif user.role == "staff":
            queryset = queryset.filter(
                unit_labels__open_proofs__opened_by=user,
                unit_labels__status=unit_status,
            ).distinct()
        else:
            queryset = queryset.none()

        search = self.request.query_params.get("search")
        category = self.request.query_params.get("category")

        if search:
            queryset = queryset.filter(name__icontains=search.strip())

        if category:
            queryset = queryset.filter(category_id=category)

        return queryset

    def list(self, request, *args, **kwargs):
        try:
            queryset = self.filter_queryset(self.get_queryset())

            page = self.paginate_queryset(queryset)
            if page is not None:
                serializer = self.get_serializer(
                    page,
                    many=True,
                    context={"request": request}
                )

                if self.paginator:
                    self.paginator.message = "Products fetched successfully."

                return self.get_paginated_response(serializer.data)

            serializer = self.get_serializer(
                queryset,
                many=True,
                context={"request": request}
            )
            return Response(
                {
                    "success": True,
                    "message": "Products fetched successfully.",
                    "count": queryset.count(),
                    "data": serializer.data,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {
                    "success": False,
                    "message": "Failed to fetch products.",
                    "errors": {
                        "detail": [str(e)]
                    },
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
            
# open product details
class OpenedProductDetailView(generics.RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = OpenedProductDetailSerializer
    lookup_field = "pk"

    def get_queryset(self):
        user = self.request.user

        queryset = (
            Product.objects
            .select_related("category", "created_by")
            .prefetch_related("unit_labels__batch", "batches", "open_proofs__opened_by")
            .filter(
                is_deleted=False,
                unit_labels__status="opened",
            )
            .distinct()
        )

        if user.role == RoleChoices.SUPER_ADMIN:
            return queryset

        if user.role == RoleChoices.ADMIN:
            return queryset.filter(
                Q(created_by=user) | Q(created_by__isnull=True)
            ).distinct()

        if user.role == RoleChoices.STAFF:
            return queryset.filter(unit_labels__status="opened").distinct()

        return queryset.none()

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance)

        return Response(
            {
                "message": "Opened product details fetched successfully.",
                "data": serializer.data,
            },
            status=status.HTTP_200_OK,
        )






# # product open proofed list

class ProductOpenProofListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ProductOpenProofSerializer
    # pagination_class = CustomPagination
    filter_backends = [SearchFilter, OrderingFilter]

    search_fields = [
        "scanned_barcode",
        "product__name",
        "product__category__name",
        "opened_by__name",
        "unit__unique_barcode",
        "unit__batch__batch_code",
    ]

    ordering_fields = ["created_at", "opened_at"]
    ordering = ["-created_at"]

    def get_queryset(self):
        user = self.request.user
        today = timezone.localdate()
        tomorrow = today + timedelta(days=1)
        third_day = today + timedelta(days=3)

        queryset = (
            ProductOpenProof.objects.select_related(
                "unit",
                "unit__batch",
                "product",
                "product__category",
                "opened_by",
                "product__created_by",
            )
            .annotate(
                effective_expiry_date=Coalesce(
                    "unit__opened_expiry_date",
                    "unit__batch__expiry_date",
                    "product__expiry_date",
                )
            )
            .annotate(
                item_status=Case(
                    When(
                        Q(product__is_deleted=True)
                        | Q(product__status="removed")
                        | Q(effective_expiry_date__lt=today),
                        then=Value("remove_item"),
                    ),
                    When(
                        effective_expiry_date__lte=tomorrow,
                        then=Value("urgent"),
                    ),
                    When(
                        effective_expiry_date__lte=third_day,
                        then=Value("expiring_soon"),
                    ),
                    default=Value("open_item"),
                    output_field=CharField(),
                )
            )
            .order_by("-created_at")
        )

        if user.role == RoleChoices.SUPER_ADMIN:
            pass
        elif user.role == RoleChoices.ADMIN:
            queryset = queryset.filter(
                Q(product__created_by=user) | Q(product__created_by__isnull=True)
            )
        elif user.role == RoleChoices.STAFF:
            queryset = queryset.filter(
                Q(opened_by=user) | Q(opened_by__isnull=True)
            )
        else:
            return ProductOpenProof.objects.none()

        barcode = self.request.query_params.get("barcode")
        product_id = self.request.query_params.get("product")
        unit_id = self.request.query_params.get("unit")
        status_param = self.request.query_params.get("status")

        if barcode:
            queryset = queryset.filter(scanned_barcode__icontains=barcode.strip())

        if product_id:
            queryset = queryset.filter(product_id=product_id)

        if unit_id:
            queryset = queryset.filter(unit_id=unit_id)

        if status_param:
            status_alias_map = {
                "removed": "remove_item",
                "remove": "remove_item",
                "remove_item": "remove_item",
                "open": "open_item",
                "open_item": "open_item",
                "urgent": "urgent",
                "expiring_soon": "expiring_soon",
            }

            requested_statuses = {
                status_alias_map.get(item.strip().lower())
                for item in status_param.split(",")
                if item.strip()
            }

            valid_statuses = {status for status in requested_statuses if status is not None}

            if valid_statuses:
                queryset = queryset.filter(item_status__in=valid_statuses)
            else:
                queryset = queryset.none()

        return queryset


# product open proved


class ProductOpenProofDetailView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ProductOpenProofSerializer

    def get_queryset(self):
        user = self.request.user

        queryset = ProductOpenProof.objects.select_related(
            "unit",
            "unit__batch",
            "product",
            "product__category",
            "opened_by",
            "product__created_by",
        )

        if user.role == RoleChoices.SUPER_ADMIN:
            return queryset

        if user.role == RoleChoices.ADMIN:
            return queryset.filter(
                Q(product__created_by=user) | Q(product__created_by__isnull=True)
            )

        if user.role == RoleChoices.STAFF:
            return queryset.filter(
                Q(opened_by=user) | Q(opened_by__isnull=True)
            )

        return queryset.none()

    def get_object(self):
        pk = self.kwargs.get("pk")
        return self.get_queryset().filter(pk=pk).first()

    def get(self, request, *args, **kwargs):
        try:
            proof = self.get_object()

            if not proof:
                return Response(
                    {
                        "success": False,
                        "message": "Product open proof not found.",
                        "errors": {
                            "detail": ["No matching product open proof found for this user."]
                        },
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            serializer = self.get_serializer(proof, context={"request": request})

            return Response(
                {
                    "success": True,
                    "message": "Product open proof details fetched successfully.",
                    "data": serializer.data,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {
                    "success": False,
                    "message": "Failed to fetch product open proof details.",
                    "errors": {
                        "detail": [str(e)],
                        "type": [e.__class__.__name__],
                    },
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# product unit sold
class ProductUnitSoldView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        unit = ProductUnitLabel.objects.filter(pk=pk).first()

        if not unit:
            return Response(
                {"message": "Product unit not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            unit = mark_unit_sold(unit)
            return Response(
                {
                    "message": "Unit sold successfully.",
                    "data": ProductUnitLabelSerializer(unit).data,
                },
                status=status.HTTP_200_OK,
            )
        except DjangoValidationError as e:
            return Response(
                {
                    "message": "Unit sale failed.",
                    "errors": e.message_dict if hasattr(e, "message_dict") else e.messages,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            return Response(
                {
                    "message": "Something went wrong while selling the unit.",
                    "error": str(e),
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )



# product scan by barcode
class ProductScanByBarcodeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        barcode = (request.data.get("barcode") or "").strip()

        if not barcode:
            return Response(
                {
                    "success": False,
                    "message": "Barcode is required.",
                    "errors": {
                        "barcode": ["This field is required."]
                    },
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            product = (
                Product.objects.select_related("category")
                .prefetch_related(
                    Prefetch(
                        "batches",
                        queryset=ProductBatch.objects.filter(
                            available_quantity__gt=0,
                            status__in=["available", "opened"],
                        ).order_by("expiry_date", "created_at"),
                    )
                )
                .filter(barcode=barcode, is_deleted=False)
                .first()
            )

            if not product:
                return Response(
                    {
                        "success": False,
                        "message": "Product not found.",
                        "errors": {
                            "barcode": ["No product found for this barcode."]
                        },
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            serializer = ProductScanSellResponseSerializer(product, context={"request": request})
            return Response(
                {
                    "success": True,
                    "message": "Product fetched successfully.",
                    "data": serializer.data,
                },
                status=status.HTTP_200_OK,
            )

        except Exception:
            logger.exception("Failed to scan product barcode=%s", barcode)
            return Response(
                {
                    "success": False,
                    "message": "Something went wrong while scanning barcode.",
                    "errors": {
                        "detail": ["Internal server error."]
                    },
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )



class ProductScanSellView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ScanSellProductSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                {
                    "success": False,
                    "message": "Scan sell failed.",
                    "errors": serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        quantity = serializer.validated_data["quantity"]
        batch_id = serializer.validated_data["batch_id"]

        try:
            result = sell_product_by_barcode(
                batch_id=batch_id,
                quantity=quantity,
                user=request.user,
            )

            return Response(
                {
                    "success": True,
                    "message": "Product sold successfully.",
                    "data": {
                        "product_id": str(result["product"].id),
                        "product_name": result["product"].name,
                        "barcode": result["product"].barcode,
                        "sold_quantity": result["sold_quantity"],
                        "sold_units": ProductUnitLabelSerializer(
                            result["sold_units"],
                            many=True
                        ).data,
                        "updated_batches": ProductBatchSerializer(
                            result["updated_batches"],
                            many=True
                        ).data,
                    },
                },
                status=status.HTTP_200_OK,
            )

        except DjangoValidationError as e:
            return Response(
                {
                    "success": False,
                    "message": "Scan sell failed.",
                    "errors": (
                        e.message_dict
                        if hasattr(e, "message_dict")
                        else {"detail": e.messages}
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        except Exception as e:
            logger.exception("Failed to sell product by batch_id=%s", batch_id)
            return Response(
                {
                    "success": False,
                    "message": "Something went wrong while selling product.",
                    "errors": {
                        "detail": [str(e)]
                    },
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# unit remove



class ProductUnitRemoveView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        unit = (
            ProductUnitLabel.objects
            .select_related("product", "batch")
            .filter(pk=pk)
            .first()
        )

        if not unit:
            return Response(
                {
                    "success": False,
                    "message": "Unit not found.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            unit = mark_unit_removed(unit)
            unit.refresh_from_db()

            return Response(
                {
                    "success": True,
                    "message": "Unit removed successfully.",
                    "data": ProductUnitLabelSerializer(unit).data,
                    "product_status": unit.product.status,
                    "batch_status": unit.batch.status if unit.batch else None,
                    "counts": get_product_unit_status_counts(unit.product),
                },
                status=status.HTTP_200_OK,
            )

        except DjangoValidationError as e:
            return Response(
                {
                    "success": False,
                    "message": "Unit remove failed.",
                    "errors": e.message_dict if hasattr(e, "message_dict") else {"detail": e.messages},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        except Exception as e:
            return Response(
                {
                    "success": False,
                    "message": "Something went wrong while removing the unit.",
                    "errors": {
                        "detail": [str(e)]
                    },
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )



# food saving summary (PRODUCTION LEVEL)



class FoodSavingWeekdaySummaryView(APIView):
    permission_classes = [IsAuthenticated]

    WEEKDAY_MAP = {
        0: "Mon",
        1: "Tue",
        2: "Wed",
        3: "Thu",
        4: "Fri",
        5: "Sat",
        6: "Sun",
    }

    # =====================================
    # FOOD SAVING WINDOW
    # =====================================
    FOOD_SAVE_THRESHOLD_DAYS = 3

    def get(self, request):

        user = request.user

        # =====================================
        # TEAM SCOPING
        # =====================================

        if user.role == RoleChoices.ADMIN:

            staff_ids = User.objects.filter(
                role=RoleChoices.STAFF,
                staff_invitation__invited_by=user
            ).values_list("id", flat=True)

            allowed_user_ids = list(staff_ids) + [user.id]

        elif user.role == RoleChoices.STAFF:

            admin = getattr(user.staff_invitation, "invited_by", None)

            allowed_user_ids = [user.id]

            if admin:
                allowed_user_ids.append(admin.id)

        else:
            allowed_user_ids = [user.id]

        # =====================================
        # BASE QUERYSET
        # =====================================

        queryset = ProductUnitLabel.objects.select_related(
            "product",
            "batch",
            "sold_by",
        ).filter(
            product__created_by_id__in=allowed_user_ids,
            status=ProductUnitStatusChoices.SOLD,
            sold_at__isnull=False,
        )

        # =====================================
        # OPTIONAL FILTERS
        # =====================================

        category = request.query_params.get("category")
        start_date = request.query_params.get("start_date")
        end_date = request.query_params.get("end_date")

        if category:
            queryset = queryset.filter(
                product__category_id=category
            )

        if start_date:
            queryset = queryset.filter(
                sold_at__date__gte=start_date
            )

        if end_date:
            queryset = queryset.filter(
                sold_at__date__lte=end_date
            )

        # =====================================
        # FOOD SAVING CALCULATION
        # =====================================

        weekday_summary = defaultdict(lambda: {
            "total_food_quantity": 0,
            "total_products": 0,
            "total_food_value": Decimal("0.00"),
        })

        for unit in queryset:

            product = unit.product

            # =====================================
            # ACTIVE EXPIRY
            # =====================================

            active_expiry = (
                unit.opened_expiry_date
                if unit.opened_expiry_date
                else product.expiry_date
            )

            # =====================================
            # SAFETY CHECK
            # =====================================

            if not active_expiry:
                continue

            sold_date = unit.sold_at.date()

            # =====================================
            # DAYS BEFORE EXPIRY
            # =====================================

            days_before_expiry = (
                active_expiry - sold_date
            ).days

            # =====================================
            # FOOD SAVED LOGIC
            # =====================================
            # SOLD close to expiry
            # but BEFORE expiry
            # =====================================

            is_food_saved = (
                0 <= days_before_expiry <= self.FOOD_SAVE_THRESHOLD_DAYS
            )

            if not is_food_saved:
                continue

            # =====================================
            # WEEKDAY
            # =====================================

            weekday_number = unit.sold_at.weekday()

            summary = weekday_summary[weekday_number]

            summary["total_food_quantity"] += 1
            summary["total_products"] += 1
            summary["total_food_value"] += product.price

        # =====================================
        # FINAL RESPONSE
        # =====================================

        data = []

        for weekday_number in range(7):

            item = weekday_summary.get(weekday_number, {})

            data.append({
                "weekday": self.WEEKDAY_MAP.get(weekday_number),
                "weekday_number": weekday_number + 1,

                # KEEPING YOUR RESPONSE FORMAT
                "total_food_quantity": item.get(
                    "total_food_quantity",
                    0
                ),

                "total_products": item.get(
                    "total_products",
                    0
                ),

                "total_food_value": float(
                    item.get(
                        "total_food_value",
                        0
                    )
                ),
            })

        return Response(
            {
                "success": True,
                "message": "Food saving weekday summary fetched successfully.",
                "count": len(data),
                "data": data,
            },
            status=200,
        )
        
# search api

class GlobalSearchView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            search = (request.query_params.get("search") or "").strip()
            user = request.user

            if not search:
                return Response(
                    {
                        "success": False,
                        "message": "Search query is required.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            product_data = []
            category_data = []
            user_data = []
            staff_data = []
            all_results = []

            # ----------------------------------------
            # CATEGORY SEARCH (ADMIN + STAFF ONLY)
            # ----------------------------------------
            if user.role != RoleChoices.SUPER_ADMIN:
                categories = ProductCategory.objects.filter(
                    name__icontains=search
                )[:10]

                category_data = ProductCategorySerializer(
                    categories,
                    many=True,
                    context={"request": request},
                ).data

            # ----------------------------------------
            # SUPER ADMIN (ONLY ADMIN LIST)
            # ----------------------------------------
            if user.role == RoleChoices.SUPER_ADMIN:

                admins = (
                    User.objects.filter(role=RoleChoices.ADMIN)
                    .filter(
                        Q(name__icontains=search)
                        | Q(email__icontains=search)
                        | Q(phone__icontains=search)
                    )[:10]
                )

                user_data = StaffListSerializer(
                    admins,
                    many=True,
                    context={"request": request},
                ).data

            # ----------------------------------------
            # ADMIN (PRODUCT + CATEGORY + STAFF)
            # ----------------------------------------
            elif user.role == RoleChoices.ADMIN:

                invited_by = getattr(
                    getattr(user, "staff_invitation", None),
                    "invited_by",
                    None
                )

                # ✅ FIXED PRODUCT SEARCH (IMPORTANT)
                products = (
                    Product.objects.select_related("category", "created_by")
                    .filter(is_deleted=False)
                    .filter(
                        Q(created_by=user) | Q(created_by=invited_by)
                    )
                    .filter(
                        Q(name__icontains=search)
                        | Q(category__name__icontains=search)
                        | Q(created_by__name__icontains=search)
                        | Q(created_by__email__icontains=search)
                        | Q(created_by__phone__icontains=search)
                    )
                    .distinct()[:10]
                )

                product_data = ProductListSerializer(
                    products,
                    many=True,
                    context={"request": request},
                ).data

                categories = ProductCategory.objects.filter(
                    Q(created_by=user) | Q(created_by=invited_by),
                    name__icontains=search
                )[:10]

                category_data = ProductCategorySerializer(
                    categories,
                    many=True,
                    context={"request": request},
                ).data

                staffs = (
                    User.objects.filter(role=RoleChoices.STAFF)
                    .filter(
                        Q(name__icontains=search)
                        | Q(email__icontains=search)
                        | Q(phone__icontains=search)
                    )[:10]
                )

                staff_data = StaffListSerializer(
                    staffs,
                    many=True,
                    context={"request": request},
                ).data

            # ----------------------------------------
            # STAFF (PRODUCT + CATEGORY ONLY)
            # ----------------------------------------
            elif user.role == RoleChoices.STAFF:

                # staff sees only their admin scope
                invited_by = getattr(
                    getattr(user, "staff_invitation", None),
                    "invited_by",
                    None
                )

                products = (
                    Product.objects.select_related("category", "created_by")
                    .filter(
                        is_deleted=False,
                        created_by=invited_by
                    )
                    .filter(
                        Q(name__icontains=search)
                        | Q(category__name__icontains=search)
                    )
                    .distinct()[:10]
                )

                product_data = ProductListSerializer(
                    products,
                    many=True,
                    context={"request": request},
                ).data

                categories = ProductCategory.objects.filter(
                    Q(created_by=invited_by),
                    name__icontains=search
                )[:10]

                category_data = ProductCategorySerializer(
                    categories,
                    many=True,
                    context={"request": request},
                ).data

            else:
                return Response(
                    {
                        "success": False,
                        "message": "You do not have permission to perform this search.",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            # ----------------------------------------
            # FLAT RESPONSE (UNCHANGED)
            # ----------------------------------------

            for item in product_data:
                all_results.append(
                    {
                        "type": "product",
                        "id": item.get("id"),
                        "name": item.get("name"),
                        "category": item.get("category_name"),
                        "price": item.get("price"),
                        "quantity": item.get("quantity"),
                        "image": item.get("category_image"),
                    }
                )

            for item in category_data:
                all_results.append(
                    {
                        "type": "category",
                        "id": item.get("id"),
                        "name": item.get("name"),
                        "image": item.get("image"),
                    }
                )

            for item in user_data:
                all_results.append(
                    {
                        "type": "user",
                        "id": item.get("id"),
                        "name": item.get("name"),
                        "email": item.get("email"),
                        "phone": item.get("phone"),
                        "role": item.get("role"),
                        "profile_image": item.get("profile_image"),
                    }
                )

            for item in staff_data:
                all_results.append(
                    {
                        "type": "staff",
                        "id": item.get("id"),
                        "name": item.get("name"),
                        "email": item.get("email"),
                        "phone": item.get("phone"),
                        "role": item.get("role"),
                        "profile_image": item.get("profile_image"),
                    }
                )

            return Response(
                {
                    "success": True,
                    "message": "Search results fetched successfully.",
                    "data": {
                        "results": all_results,
                    },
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


# product batch remove by quantity


from products.models import ProductBatch
from products.serializers import ProductBatchDetailSerializer, BatchRemoveByQuantitySerializer
from products.services import remove_batch_units_by_quantity
from accounts.enums import RoleChoices
from django.db.models import Q


class ProductBatchRemoveByQuantityView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        batch_qs = (
            ProductBatch.objects
            .select_related("product", "product__created_by")
            .prefetch_related("unit_labels")
            .filter(product__is_deleted=False)
        )

        user = request.user
        if getattr(user, "role", None) == RoleChoices.ADMIN:
            batch_qs = batch_qs.filter(
                Q(product__created_by=user) | Q(product__created_by__isnull=True)
            )

        batch = batch_qs.filter(pk=pk).first()

        if not batch:
            return Response(
                {
                    "success": False,
                    "message": "Batch not found.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = BatchRemoveByQuantitySerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {
                    "success": False,
                    "message": "Batch remove failed.",
                    "errors": serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = remove_batch_units_by_quantity(
                batch=batch,
                quantity=serializer.validated_data["quantity"],
            )

            return Response(
                {
                    "success": True,
                    "message": f'{result["removed_quantity"]} unit(s) removed successfully.',
                    "data": ProductBatchDetailSerializer(
                        result["batch"],
                        context={"request": request},
                    ).data,
                    "removed_quantity": result["removed_quantity"],
                    "removed_unit_ids": result["removed_unit_ids"],
                    "product_status": result["product"].status,
                    "batch_status": result["batch"].status,
                    "counts": result["counts"],
                },
                status=status.HTTP_200_OK,
            )

        except DjangoValidationError as e:
            return Response(
                {
                    "success": False,
                    "message": "Batch remove failed.",
                    "errors": e.message_dict if hasattr(e, "message_dict") else {
                        "detail": e.messages if hasattr(e, "messages") else [str(e)]
                    },
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        except Exception as e:
            return Response(
                {
                    "success": False,
                    "message": "Something went wrong while removing batch units.",
                    "errors": {
                        "detail": [str(e)]
                    },
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )