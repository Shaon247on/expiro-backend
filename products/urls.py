from django.urls import path
from products.views import (
    ProductCategoryListCreateView,
    ProductCategoryDetailView,
    ProductListCreateView,
    ProductDetailView,
    # ProductUnitScanOpenView,
    ProductUnitScanOpenView,
    ProductScanOpenFromBatchView,
    ProductUnitSoldView,
    ProductUnitRemoveView,

    ProductOpenProofListView,
    ProductOpenProofDetailView,
    OpenedProductListView,
    OpenedProductDetailView,
    ProductBatchListView,
    ProductBatchDetailView,
    FoodSavingWeekdaySummaryView,
    ProductBatchListCreateView,
    ProductScanView,
    ProductBatchGetByBarcodeView,
    ProductScanByBarcodeView,
    ProductScanSellView,
    GlobalSearchView,
    ProductBatchRemoveByQuantityView

)


urlpatterns = [
    # Category
    path("categories/", ProductCategoryListCreateView.as_view(), name="category-list-create"),
    path("categories/<uuid:pk>/", ProductCategoryDetailView.as_view(), name="category-detail"),

    # Product
    path("products/", ProductListCreateView.as_view(), name="product-list-create"),
    path("products/<uuid:pk>/", ProductDetailView.as_view(), name="product-detail"),

    path("product-units/scan-open/", ProductUnitScanOpenView.as_view(), name="product-unit-scan-open"),
    # path("products/scan-open/batches/",ProductUnitScanOpenView.as_view(),name="product-scan-open-batches"),
    path("products/scan-open/confirm/",ProductScanOpenFromBatchView.as_view(),name="product-scan-open-confirm"),

    # Opened product list/details → staff + admin
    path("opened-products/", OpenedProductListView.as_view(), name="opened-product-list"),
    path("opened-products/<uuid:pk>/", OpenedProductDetailView.as_view(), name="opened-product-detail"),

    path("products/<uuid:product_id>/batches/",ProductBatchListCreateView.as_view(),name="product-batch-list-create"),
    path("product-batches/", ProductBatchListView.as_view(), name="product-batch-list"),
    path("product-batches/<uuid:pk>/", ProductBatchDetailView.as_view(), name="product-batch-detail"),
    path("product-batches/<uuid:pk>/remove-units/",ProductBatchRemoveByQuantityView.as_view(),name="product-batch-remove-by-quantity"),


    # Open proof list/details → admin only
    path("product-open-proofs/", ProductOpenProofListView.as_view(), name="product-open-proof-list"),
    path("product-open-proofs/<uuid:pk>/", ProductOpenProofDetailView.as_view(), name="product-ope"),
    
    path("product-units/<uuid:pk>/sold/", ProductUnitSoldView.as_view(), name="product-unit-sold"),
    path("product-units/<uuid:pk>/remove/", ProductUnitRemoveView.as_view(), name="product-unit-remove"),
    # sell product
    path("products/scan/", ProductScanByBarcodeView.as_view(), name="product-scan-by-barcode"),
    path("products/scan-sell/", ProductScanSellView.as_view(), name="product-scan-sell"),

    path("dashboard/food-saving-weekday-summary/",FoodSavingWeekdaySummaryView.as_view(),name="food-saving-weekday-summary"),

# find product
    path("products/scan/find/", ProductScanView.as_view()),
    path("products/batches/barcode/<str:barcode>/",ProductBatchGetByBarcodeView.as_view(),name="product-batches-by-barcode"),
    path("search/", GlobalSearchView.as_view(), name="product-search"),


]
