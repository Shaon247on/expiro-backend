from django.db import models
import uuid
# Create your models here.
from django.db import models
from cloudinary.models import CloudinaryField
from django.db import models
from django.utils import timezone
from django.core.validators import RegexValidator
from django.core.exceptions import ValidationError
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from accounts.enums import ShopCategoryChoices
from datetime import timedelta
from django.db import models
from django.utils import timezone
import uuid
# from accounts.enums import RoleChoices
from django.db import models



class ShopCategory(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, null=True)

    # Category Image (Cloudinary)
    image = CloudinaryField(
        "image",
        blank=True,
        null=True
    )

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

    class Meta:
        db_table = "shop_categories"
        ordering = ["name"]





class RoleChoices(models.TextChoices):
    SUPER_ADMIN = "super_admin", "Super Admin"
    ADMIN = "admin", "Admin"
    STAFF = "staff", "Staff"


phone_validator = RegexValidator(
    regex=r"^\+?[0-9]{8,15}$",
    message="Phone number must be 8 to 15 digits and may start with +.",
)


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, role=None, **extra_fields):
        """
        Create and save a regular user.
        Role is required.
        """
        if not email:
            raise ValueError("Users must have an email address.")

        if not role:
            raise ValueError("A role must be provided when creating a user.")

        email = self.normalize_email(email)

        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)

        # Admin panel access for admin/super admin
        if role in [RoleChoices.ADMIN, RoleChoices.SUPER_ADMIN]:
            extra_fields["is_staff"] = True

        user = self.model(email=email, role=role, **extra_fields)

        if password:
            user.set_password(password)
        else:
            raise ValueError("Users must have a password.")

        user.full_clean()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        """
        Create and save a superuser.
        """
        extra_fields.setdefault("role", RoleChoices.SUPER_ADMIN)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("role") != RoleChoices.SUPER_ADMIN:
            raise ValueError("Superuser must have role=SUPER_ADMIN.")

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")

        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )
    name = models.CharField(max_length=150)
    email = models.EmailField(unique=True, db_index=True)
    phone = models.CharField(
        max_length=16,
        validators=[phone_validator],
        blank=True,
        null=True,
    )
    shop_category = models.CharField(
        max_length=30,
        choices=ShopCategoryChoices.choices,
        null=True,
        blank=True
    )
    role = models.CharField(
        max_length=20,
        choices=RoleChoices.choices,
        db_index=True,
    )

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_superuser = models.BooleanField(default=False)

    last_login = models.DateTimeField(blank=True, null=True)
    date_joined = models.DateTimeField(default=timezone.now)

    groups = models.ManyToManyField(
        "auth.Group",
        related_name="accounts_users",
        blank=True,
    )
    user_permissions = models.ManyToManyField(
        "auth.Permission",
        related_name="accounts_user_permissions",
        blank=True,
    )

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name", "role"]

    class Meta:
        db_table = "users"
        ordering = ["-date_joined"]
        verbose_name = "User"
        verbose_name_plural = "Users"

    def __str__(self):
        return f"{self.email} ({self.role})"

    def clean(self):
        super().clean()

        if self.email:
            self.email = self.__class__.objects.normalize_email(self.email)

        if self.role == RoleChoices.STAFF and self.is_superuser:
            raise ValidationError("Staff user cannot be a superuser.")

    def get_full_name(self):
        return self.name or self.email

    def get_short_name(self):
        return self.name or self.email.split("@")[0]


# otp model

class OTP(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    email = models.EmailField(null=True, blank=True)
    code = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)

    def is_expired(self):
        return timezone.now() > self.created_at + timedelta(minutes=5)

    def __str__(self):
        if self.user:
            return f"{self.code} ({self.user.email})"
        return f"{self.code} ({self.email})"

    class Meta:
        db_table = "otp"
        ordering = ["-created_at"]

# invaitaion model
import uuid
from datetime import timedelta
from django.db import models
from django.utils import timezone


class StaffInvitation(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="staff_invitation"
    )
    invited_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="sent_staff_invitations",
        null=True,
        blank=True,
    )
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    expires_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    is_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.expires_at:
            self.expires_at = timezone.now() + timedelta(days=2)
        super().save(*args, **kwargs)

    def is_expired(self):
        return timezone.now() > self.expires_at

    def __str__(self):
        return f"Invite for {self.user.email}"

    class Meta:
        db_table = "staff_invitations"
        ordering = ["-created_at"]


# notifications
class NotificationPreference(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="notification_preference"
    )

    expiry_alerts = models.BooleanField(default=True)
    low_stock_alerts = models.BooleanField(default=True)
    daily_summary_email = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "notification_preferences"
        verbose_name = "Notification Preference"
        verbose_name_plural = "Notification Preferences"

    def __str__(self):
        return f"Preferences - {self.user.email}"