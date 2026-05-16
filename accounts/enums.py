from django.db import models


class RoleChoices(models.TextChoices):
    SUPER_ADMIN = "super_admin", "Super Admin"
    ADMIN = "admin", "Admin"
    STAFF = "staff", "Staff"

class ShopCategoryChoices(models.TextChoices):
    RESTAURANT = "restaurant", "Restaurant"
    SUPERMARKET = "supermarket", "Supermarket"
    LARGE_RETAILER = "large_retailer", "Large Retailer"
    CATERER= "caterer", "Caterer"
    GROCERY_STORE = "grocery_store", "Grocery Store"



