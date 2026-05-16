from django.contrib import admin
from .models import (
    WhatsAppNotificationLog,
    UserWhatsAppPreference,
)


@admin.register(WhatsAppNotificationLog)
class WhatsAppNotificationLogAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "phone",
        "status",
        "twilio_sid",
        "created_at",
        "sent_at",
    )

    list_filter = (
        "status",
        "created_at",
        "sent_at",
    )

    search_fields = (
        "phone",
        "user__email",
        "twilio_sid",
        "message",
    )

    readonly_fields = (
        "id",
        "created_at",
        "sent_at",
        "twilio_sid",
        "status",
        "error_message",
    )

    ordering = ("-created_at",)


@admin.register(UserWhatsAppPreference)
class UserWhatsAppPreferenceAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "phone",
        "is_verified",
        "is_enabled",
        "otp_code",
        "otp_expires_at",
        "updated_at",
    )

    list_filter = (
        "is_verified",
        "is_enabled",
        "created_at",
    )

    search_fields = (
        "user__email",
        "phone",
        "otp_code",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )

    fieldsets = (
        ("User Info", {
            "fields": ("user", "phone")
        }),
        ("Verification", {
            "fields": ("otp_code", "otp_expires_at", "is_verified", "is_enabled")
        }),
        ("Debug Info", {
            "fields": ("last_error",)
        }),
        ("Timestamps", {
            "fields": ("created_at", "updated_at")
        }),
    )