from rest_framework import serializers
from .models import UserWhatsAppPreference


class UserWhatsAppPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserWhatsAppPreference
        fields = [
            "phone",
            "is_verified",
            "is_enabled",
            "last_error",
            "created_at",
            "updated_at",
        ]


class SendWhatsAppOTPSerializer(serializers.Serializer):
    phone = serializers.CharField(required=False, allow_blank=True)


class VerifyWhatsAppOTPSerializer(serializers.Serializer):
    otp_code = serializers.CharField(max_length=6)


class ToggleWhatsAppNotificationSerializer(serializers.Serializer):
    is_enabled = serializers.BooleanField()


class SendWhatsAppTestSerializer(serializers.Serializer):
    message = serializers.CharField(
        required=False,
        default="WhatsApp notification test message."
    )