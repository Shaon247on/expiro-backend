from django.core.validators import RegexValidator
from rest_framework import serializers
from profiles.models import Profile, GenderChoices
from django.contrib.auth.password_validation import validate_password
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

phone_validator = RegexValidator(
    regex=r"^\+?[0-9]{8,15}$",
    message="Phone number must be 8 to 15 digits and may start with +.",
)


class ProfileDetailSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="user.name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    phone = serializers.CharField(source="user.phone", read_only=True)
    role = serializers.CharField(source="user.role", read_only=True)
    profile_image = serializers.SerializerMethodField()
    plan_type = serializers.SerializerMethodField()
    started_at = serializers.SerializerMethodField()
    expires_at = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        fields = [
            "id",
            "name",
            "email",
            "phone",
            "role",
            "first_name",
            "last_name",
            "gender",
            "date_of_birth",
            "profile_image",
            "plan_type",
            "started_at",  
            "expires_at", 
            "created_at",
            "updated_at",
        ]
    def get_profile_image(self, obj):
        try:
            return obj.profile_image.url if obj.profile_image else None
        except Exception:
            return None

    def get_plan_type(self, obj):
        try:
            return obj.user.subscription.plan.plan_type if obj.user.subscription else None
        except Exception:
            return None

    #  NEW METHODS
    def get_started_at(self, obj):
        try:
            sub = obj.user.subscription
            return sub.started_at if sub else None
        except Exception:
            return None

    def get_expires_at(self, obj):
        try:
            sub = obj.user.subscription
            return sub.expires_at if sub else None
        except Exception:
            return None


class ProfileUpdateSerializer(serializers.ModelSerializer):
    name = serializers.CharField(required=False, allow_blank=True)
    email = serializers.EmailField(required=False)
    phone = serializers.CharField(
        required=False,
        allow_blank=True,
        validators=[phone_validator]
    )

    class Meta:
        model = Profile
        fields = [
            "name",
            "email",
            "phone",
            "first_name",
            "last_name",
            "gender",
            "date_of_birth",
            "profile_image",
        ]

    def validate_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Name must be at least 2 characters.")
        return value

    def validate_email(self, value):
        value = value.strip().lower()
        user = self.instance.user
        qs = user.__class__.objects.filter(email__iexact=value).exclude(pk=user.pk)
        if qs.exists():
            raise serializers.ValidationError("This email is already in use.")
        return value

    def validate_gender(self, value):
        if value and value not in GenderChoices.values:
            raise serializers.ValidationError("Invalid gender selected.")
        return value

    def update(self, instance, validated_data):
        user = instance.user

        name = validated_data.pop("name", None)
        email = validated_data.pop("email", None)
        phone = validated_data.pop("phone", None)

        if name is not None:
            user.name = name

        if email is not None:
            user.email = email

        if phone is not None:
            user.phone = phone

        user.save()

        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        instance.save()
        return instance



# change password
class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(
        write_only=True,
        required=True,
        style={"input_type": "password"},
        error_messages={"required": _("Current password is required")},
    )
    new_password = serializers.CharField(
        write_only=True,
        required=True,
        validators=[validate_password],
        style={"input_type": "password"},
        error_messages={"required": _("New password is required")},
    )
    confirm_new_password = serializers.CharField(
        write_only=True,
        required=True,
        style={"input_type": "password"},
        error_messages={"required": _("Please confirm your new password")},
    )

    def validate_current_password(self, value):
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError(_("Current password is incorrect"))
        return value

    def validate(self, attrs):
        if attrs["new_password"] != attrs["confirm_new_password"]:
            raise serializers.ValidationError(
                {"confirm_new_password": _("New passwords do not match")}
            )

        if attrs["current_password"] == attrs["new_password"]:
            raise serializers.ValidationError(
                {"new_password": _("New password cannot be the same as the current password")}
            )

        return attrs

    def save(self, **kwargs):
        user = self.context["request"].user
        user.set_password(self.validated_data["new_password"])
        user.save(update_fields=["password"])
        return user