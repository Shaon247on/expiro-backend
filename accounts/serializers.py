from django.core.validators import RegexValidator
from rest_framework import serializers

from accounts.models import User, ShopCategory
from accounts.enums import RoleChoices,ShopCategoryChoices
from django.contrib.auth import authenticate, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from accounts.models import User, OTP
from accounts.utils import generate_otp, send_otp_email
from .models import phone_validator
from django.contrib.auth import authenticate




class SignupSerializer(serializers.Serializer):
    name = serializers.CharField(
        max_length=150,
        validators=[
            RegexValidator(
                regex=r"^[A-Za-z\s]+$",
                message="Name can only contain letters and spaces.",
            )
        ],
        error_messages={
            "blank": "Name field is required.",
            "required": "Please provide your name.",
        },
    )

    email = serializers.EmailField(
        error_messages={
            "invalid": "Enter a valid email address.",
            "required": "Email field is required.",
            "blank": "Email cannot be empty.",
        }
    )

    phone = serializers.CharField(
        validators=[phone_validator],
        error_messages={
            "required": "Phone number is required.",
            "blank": "Phone number cannot be empty.",
        }
    )

    shop_category = serializers.ChoiceField(
        choices=ShopCategoryChoices.choices,
        error_messages={
            "required": "Shop category is required.",
            "invalid_choice": "Invalid shop category.",
        }
    )

    password = serializers.CharField(
        write_only=True,
        min_length=8,
        error_messages={
            "min_length": "Password must be at least 8 characters long.",
            "blank": "Password field cannot be empty.",
            "required": "Password is required.",
        },
    )

    confirm_password = serializers.CharField(
        write_only=True,
        min_length=8,
        error_messages={
            "min_length": "Confirm password must be at least 8 characters long.",
            "blank": "Confirm password field cannot be empty.",
            "required": "Confirm password is required.",
        },
    )

    role = serializers.ChoiceField(
        choices=RoleChoices.choices,
        error_messages={
            "required": "Role field is required.",
            "invalid_choice": "Invalid role. Choose a valid role.",
        }
    )

    allow_notification = serializers.BooleanField(required=False, default=False)


# ---------------------------------
# LOGIN SERIALIZER
# ---------------------------------

# updated views
class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        request = self.context.get("request")
        email = attrs.get("email", "").strip().lower()
        password = attrs.get("password")

        user = authenticate(request=request, username=email, password=password)

        if not user:
            raise serializers.ValidationError({"detail": "Invalid email or password."})
        
        # banned / inactive check first
        if not user.is_active:
            raise serializers.ValidationError(
                {"detail": ["This account has been banned. Please contact support."]}
            )

        if not user.is_active:
            raise serializers.ValidationError({"detail": "User account is disabled."})

        attrs["user"] = user
        return attrs


class LoginUserSerializer(serializers.ModelSerializer):
    profile_image = serializers.SerializerMethodField()
    plan_type = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "name",
            "role",
            "phone",
            "shop_category",
            "plan_type",
            "is_active", 
            "profile_image",
        ]
    def get_plan_type(self, obj):
        subscription = getattr(obj, "subscription", None)

        if not subscription:
            return None

        if subscription.status != "active":
            return None

        return subscription.plan.plan_type if subscription.plan else None

    def get_profile_image(self, obj):
        request = self.context.get("request")

        profile = getattr(obj, "profile", None)
        if not profile:
            return None

        image = getattr(profile, "profile_image", None)
        if not image:
            return None

        try:
            image_url = image.url
        except Exception:
            return None

        if not image_url:
            return None

        try:
            return request.build_absolute_uri(image_url)
        except Exception:
            return image_url


# token validy



class CustomTokenRefreshSerializer(TokenRefreshSerializer):
    refresh = serializers.CharField(required=True)

    default_error_messages = {
        "no_active_account": "Invalid refresh token.",
        "invalid": "Invalid or expired refresh token.",
    }
# ---------------------------------
# SEND OTP SERIALIZER
# ---------------------------------
class SendOTPSerializer(serializers.Serializer):
    email = serializers.EmailField(
        error_messages={
            "required": "Email is required.",
            "blank": "Email cannot be empty.",
            "invalid": "Enter a valid email address.",
        }
    )

    def validate_email(self, value):
        value = value.strip().lower()

        user = User.objects.filter(email__iexact=value).first()
        if not user:
            raise serializers.ValidationError("User with this email does not exist.")

        self.context["user"] = user
        return value

    def create(self, validated_data):
        user = self.context["user"]

        # remove previous OTPs for clean latest-flow
        OTP.objects.filter(user=user).delete()

        code = generate_otp()
        OTP.objects.create(user=user, email=user.email, code=code)

        send_otp_email(user.email, code, name=user.name)
        return user


# ---------------------------------
# RESEND OTP SERIALIZER
# ---------------------------------
class ResendOTPSerializer(serializers.Serializer):
    email = serializers.EmailField(
        error_messages={
            "required": "Email is required.",
            "blank": "Email cannot be empty.",
            "invalid": "Enter a valid email address.",
        }
    )

    def validate_email(self, value):
        value = value.strip().lower()
        return value


# ---------------------------------
# VERIFY OTP SERIALIZER (SIGNUP / EMAIL VERIFY)
# ---------------------------------
# class VerifyOTPSerializer(serializers.Serializer):
#     email = serializers.EmailField(
#         error_messages={
#             "required": "Email is required.",
#             "blank": "Email cannot be empty.",
#             "invalid": "Enter a valid email address.",
#         }
#     )
#     otp = serializers.CharField(
#         max_length=6,
#         min_length=6,
#         error_messages={
#             "required": "OTP is required.",
#             "blank": "OTP cannot be empty.",
#         }
#     )

#     def validate(self, attrs):
#         email = attrs.get("email", "").strip().lower()
#         otp_code = attrs.get("otp", "").strip()

#         otp_obj = OTP.objects.filter(email__iexact=email, code=otp_code).order_by("-created_at").first()

#         if not otp_obj:
#             raise serializers.ValidationError({"detail": "Invalid OTP."})

#         if otp_obj.is_expired():
#             raise serializers.ValidationError({"detail": "OTP has expired."})

#         attrs["otp_instance"] = otp_obj
#         attrs["email"] = email
#         return attrs

class VerifyOTPSerializer(serializers.Serializer):
    email = serializers.EmailField(
        error_messages={
            "required": "Email is required.",
            "blank": "Email cannot be empty.",
            "invalid": "Enter a valid email address.",
        }
    )

    otp = serializers.CharField(
        max_length=6,
        min_length=6,
        error_messages={
            "required": "OTP is required.",
            "blank": "OTP cannot be empty.",
        }
    )

    # ✅ ADD THIS FIELD
    plan_type = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        email = attrs.get("email", "").strip().lower()
        otp_code = attrs.get("otp", "").strip()
        plan_type = attrs.get("plan_type", None)

        otp_obj = OTP.objects.filter(
            email__iexact=email,
            code=otp_code
        ).order_by("-created_at").first()

        if not otp_obj:
            raise serializers.ValidationError({"detail": "Invalid OTP."})

        if otp_obj.is_expired():
            raise serializers.ValidationError({"detail": "OTP has expired."})

        attrs["otp_instance"] = otp_obj
        attrs["email"] = email
        attrs["plan_type"] = plan_type  # ✅ store it

        return attrs

# ---------------------------------
# VERIFY OTP SERIALIZER (FORGOT PASSWORD)
# ---------------------------------
class VerifyOTPForgetSerializer(serializers.Serializer):
    email = serializers.EmailField(
        error_messages={
            "required": "Email is required.",
            "blank": "Email cannot be empty.",
            "invalid": "Enter a valid email address.",
        }
    )
    code = serializers.CharField(
        max_length=6,
        min_length=6,
        error_messages={
            "required": "OTP code is required.",
            "blank": "OTP code cannot be empty.",
        }
    )

    def validate(self, attrs):
        email = attrs.get("email", "").strip().lower()
        code = attrs.get("code", "").strip()

        user = User.objects.filter(email__iexact=email).first()
        if not user:
            raise serializers.ValidationError({"detail": "User not found."})

        otp_obj = OTP.objects.filter(user=user, code=code).order_by("-created_at").first()

        if not otp_obj:
            raise serializers.ValidationError({"detail": "Invalid OTP."})

        if otp_obj.is_expired():
            raise serializers.ValidationError({"detail": "OTP has expired."})

        attrs["user"] = user
        attrs["otp_instance"] = otp_obj
        attrs["email"] = email
        return attrs


# ---------------------------------
# RESET PASSWORD SERIALIZER
# ---------------------------------
# class ResetPasswordSerializer(serializers.Serializer):
#     new_password = serializers.CharField(
#         write_only=True,
#         min_length=8,
#         error_messages={
#             "required": "New password is required.",
#             "blank": "New password cannot be empty.",
#             "min_length": "Password must be at least 8 characters long.",
#         }
#     )
#     confirm_password = serializers.CharField(
#         write_only=True,
#         min_length=8,
#         error_messages={
#             "required": "Confirm password is required.",
#             "blank": "Confirm password cannot be empty.",
#             "min_length": "Confirm password must be at least 8 characters long.",
#         }
#     )

#     def validate(self, attrs):
#         new_password = attrs.get("new_password")
#         confirm_password = attrs.get("confirm_password")
#         user = self.context.get("user")

#         if not user:
#             raise serializers.ValidationError({"detail": "OTP verification required."})

#         if new_password != confirm_password:
#             raise serializers.ValidationError(
#                 {"confirm_password": "Passwords do not match."}
#             )

#         try:
#             password_validation.validate_password(new_password, user=user)
#         except DjangoValidationError as e:
#             raise serializers.ValidationError({"new_password": list(e.messages)})

#         attrs["user"] = user
#         return attrs

#     def save(self, **kwargs):
#         user = self.validated_data["user"]
#         user.set_password(self.validated_data["new_password"])
#         user.save(update_fields=["password"])

#         OTP.objects.filter(user=user).delete()
#         return user
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers


class ResetPasswordSerializer(serializers.Serializer):
    reset_token = serializers.CharField(required=True)
    new_password = serializers.CharField(
        write_only=True,
        required=True,
        min_length=8,
        validators=[validate_password]
    )
    confirm_password = serializers.CharField(
        write_only=True,
        required=True,
        min_length=8
    )

    def validate(self, attrs):
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError(
                {"confirm_password": "Passwords do not match."}
            )
        return attrs

# ---------------------------------
# CHANGE PASSWORD SERIALIZER
# ---------------------------------
class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(
        write_only=True,
        error_messages={
            "required": "Old password is required.",
            "blank": "Old password cannot be empty.",
        }
    )
    new_password = serializers.CharField(
        write_only=True,
        min_length=8,
        error_messages={
            "required": "New password is required.",
            "blank": "New password cannot be empty.",
            "min_length": "Password must be at least 8 characters long.",
        }
    )
    confirm_password = serializers.CharField(
        write_only=True,
        min_length=8,
        error_messages={
            "required": "Confirm password is required.",
            "blank": "Confirm password cannot be empty.",
            "min_length": "Confirm password must be at least 8 characters long.",
        }
    )

    def validate(self, attrs):
        request = self.context.get("request")
        user = request.user

        old_password = attrs.get("old_password")
        new_password = attrs.get("new_password")
        confirm_password = attrs.get("confirm_password")

        if not user.check_password(old_password):
            raise serializers.ValidationError(
                {"old_password": "Old password is incorrect."}
            )

        if new_password != confirm_password:
            raise serializers.ValidationError(
                {"confirm_password": "Passwords do not match."}
            )

        try:
            password_validation.validate_password(new_password, user=user)
        except DjangoValidationError as e:
            raise serializers.ValidationError({"new_password": list(e.messages)})

        return attrs

    def save(self, **kwargs):
        user = self.context["request"].user
        user.set_password(self.validated_data["new_password"])
        user.save(update_fields=["password"])
        return user




# invite staff serializers

from django.contrib.auth.password_validation import validate_password
from django.core.validators import RegexValidator
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from subscriptions.limits import check_limit
from accounts.enums import RoleChoices
from accounts.models import StaffInvitation, User
from accounts.utils import send_staff_invite_email


phone_validator = RegexValidator(
    regex=r"^\+?[0-9]{8,15}$",
    message="Phone number must be 8 to 15 digits and may start with +.",
)


# class CreateStaffInviteSerializer(serializers.Serializer):
#     name = serializers.CharField(max_length=150)
#     email = serializers.EmailField()
#     phone = serializers.CharField(
#         validators=[phone_validator],
#         required=False,
#         allow_blank=True,
#         allow_null=True,
#     )

#     def validate_name(self, value):
#         return value.strip()

#     def validate_email(self, value):
#         value = value.strip().lower()

#         if User.objects.filter(email__iexact=value).exists():
#             raise serializers.ValidationError("A user with this email already exists.")

#         return value

#     def validate_phone(self, value):
#         if value in (None, ""):
#             return None
#         return value.strip()
    

#     @transaction.atomic
#     def create(self, validated_data):
#         request = self.context["request"]

#         user = User.objects.create(
#             name=validated_data["name"],
#             email=validated_data["email"],
#             phone=validated_data.get("phone"),
#             role=RoleChoices.STAFF,
#             is_active=False,
#         )

#         invitation = StaffInvitation.objects.create(
#             user=user,
#             invited_by=request.user,
#         )

#         send_staff_invite_email(
#             to_email=user.email,
#             name=user.name,
#             token=str(invitation.token),
#         )

#         return user

class CreateStaffInviteSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    phone = serializers.CharField(
        validators=[phone_validator],
        required=False,
        allow_blank=True,
        allow_null=True,
    )

    def validate_name(self, value):
        return value.strip()

    def validate_email(self, value):
        value = value.strip().lower()

        # block existing user
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("A user with this email already exists.")

        return value

    def validate_phone(self, value):
        if value in (None, ""):
            return None
        return value.strip()

    @transaction.atomic
    def create(self, validated_data):
        request = self.context["request"]
        email = validated_data["email"]

        # =========================================
        # 1. BLOCK DUPLICATE INVITATION
        # =========================================
        if StaffInvitation.objects.filter(
            invited_by=request.user,
            user__email=email,
            is_used=False
        ).exists():
            raise serializers.ValidationError({
                "email": "Invitation already sent to this email."
            })

        # =========================================
        # 2. STAFF LIMIT CHECK (FREE PLAN FIX)
        # =========================================
        check_limit(
            user=request.user,
            field_name="users_limit",
            model=User,
            filter_kwargs={
                "role": RoleChoices.STAFF,
                "staff_invitation__invited_by": request.user,
                "staff_invitation__accepted_at__isnull": False,
                "is_active": True,
            }
        )

        # =========================================
        # 3. CREATE USER ONLY AFTER VALIDATION
        # =========================================
        user = User.objects.create(
            name=validated_data["name"],
            email=email,
            phone=validated_data.get("phone"),
            role=RoleChoices.STAFF,
            is_active=False,
        )

        invitation = StaffInvitation.objects.create(
            user=user,
            invited_by=request.user,
        )

        send_staff_invite_email(
            to_email=user.email,
            name=user.name,
            token=str(invitation.token),
        )

        return user

from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from rest_framework import serializers

from accounts.models import StaffInvitation


# class AcceptStaffInviteSerializer(serializers.Serializer):
#     token = serializers.UUIDField()
#     password = serializers.CharField(write_only=True, min_length=8)
#     confirm_password = serializers.CharField(write_only=True, min_length=8)

#     def validate(self, attrs):
#         token = attrs["token"]
#         password = attrs["password"]
#         confirm_password = attrs["confirm_password"]

#         if password != confirm_password:
#             raise serializers.ValidationError(
#                 {"confirm_password": "Passwords do not match."}
#             )

#         try:
#             invitation = StaffInvitation.objects.select_related("user").get(token=token)
#         except StaffInvitation.DoesNotExist:
#             raise serializers.ValidationError({"detail": "Invalid invitation token."})

#         if invitation.is_used:
#             raise serializers.ValidationError(
#                 {"detail": "This invitation has already been used."}
#             )

#         if not invitation.expires_at or timezone.now() > invitation.expires_at:
#             raise serializers.ValidationError(
#                 {"detail": "This invitation has expired."}
#             )

#         validate_password(password, user=invitation.user)

#         attrs["invitation"] = invitation
#         return attrs

#     def save(self, **kwargs):
#         invitation = self.validated_data["invitation"]
#         user = invitation.user

#         user.set_password(self.validated_data["password"])
#         user.is_active = True
#         user.save(update_fields=["password", "is_active"])

#         invitation.is_used = True
#         invitation.accepted_at = timezone.now()
#         invitation.save(update_fields=["is_used", "accepted_at"])

#         return user



class AcceptStaffInviteSerializer(serializers.Serializer):
    token = serializers.UUIDField()
    password = serializers.CharField(write_only=True, min_length=8)
    confirm_password = serializers.CharField(write_only=True, min_length=8)

    def validate(self, attrs):
        token = attrs["token"]
        password = attrs["password"]
        confirm_password = attrs["confirm_password"]

        if password != confirm_password:
            raise serializers.ValidationError({
                "confirm_password": ["Passwords do not match."]
            })

        invitation = (
            StaffInvitation.objects
            .select_related("user")
            .filter(token=token)
            .first()
        )

        if not invitation:
            raise serializers.ValidationError({
                "detail": ["Invalid invitation token."]
            })

        if invitation.is_used:
            raise serializers.ValidationError({
                "detail": ["This invitation has already been used."]
            })

        if invitation.is_expired():
            raise serializers.ValidationError({
                "detail": ["This invitation token has expired."]
            })

        attrs["invitation"] = invitation
        return attrs

    def save(self, **kwargs):
        invitation = self.validated_data["invitation"]
        password = self.validated_data["password"]

        user = invitation.user
        user.set_password(password)
        user.is_active = True
        user.save(update_fields=["password", "is_active"])

        invitation.is_used = True
        invitation.accepted_at = timezone.now()
        invitation.save(update_fields=["is_used", "accepted_at"])

        return user
        
class StaffListSerializer(serializers.ModelSerializer):
    profile_image = serializers.SerializerMethodField()
    invitation_token = serializers.SerializerMethodField()
    invitation_expires_at = serializers.SerializerMethodField()
    invitation_is_used = serializers.SerializerMethodField()
    invitation_accepted_at = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "name",
            "email",
            "phone",
            "role",
            "is_active",
            "profile_image",
            "date_joined",
            "invitation_token",
            "invitation_expires_at",
            "invitation_is_used",
            "invitation_accepted_at",
        ]

    def get_profile_image(self, obj):
        try:
            if hasattr(obj, "profile") and obj.profile and obj.profile.profile_image:
                return obj.profile.profile_image.url
            return None
        except Exception:
            return None


    def get_invitation_token(self, obj):
        invitation = getattr(obj, "staff_invitation", None)
        return str(invitation.token) if invitation else None

    def get_invitation_expires_at(self, obj):
        invitation = getattr(obj, "staff_invitation", None)
        return invitation.expires_at if invitation else None

    def get_invitation_is_used(self, obj):
        invitation = getattr(obj, "staff_invitation", None)
        return invitation.is_used if invitation else None

    def get_invitation_accepted_at(self, obj):
        invitation = getattr(obj, "staff_invitation", None)
        return invitation.accepted_at if invitation else None


class StaffBanSerializer(serializers.Serializer):
    is_active = serializers.BooleanField()

    def validate_is_active(self, value):
        return value


class StaffRemoveSerializer(serializers.Serializer):
    confirm = serializers.BooleanField()

    def validate_confirm(self, value):
        if value is not True:
            raise serializers.ValidationError("Please confirm staff removal.")
        return value



# notification serializers
from rest_framework import serializers
from accounts.models import NotificationPreference


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationPreference
        fields = [
            "expiry_alerts",
            "low_stock_alerts",
            "daily_summary_email",
        ]


class NotificationPreferenceDetailSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(source="user.id", read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_role = serializers.CharField(source="user.role", read_only=True)

    class Meta:
        model = NotificationPreference
        fields = [
            "user_id",
            "user_email",
            "user_role",
            "expiry_alerts",
            "low_stock_alerts",
            "daily_summary_email",
            "created_at",
            "updated_at",
        ]