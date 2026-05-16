import random

from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    UserWhatsAppPreference,
    WhatsAppNotificationLog,
    NotificationStatusChoices,
)
from .serializers import (
    UserWhatsAppPreferenceSerializer,
    SendWhatsAppOTPSerializer,
    VerifyWhatsAppOTPSerializer,
    ToggleWhatsAppNotificationSerializer,
    SendWhatsAppTestSerializer,
)
from .services import normalize_whatsapp_number, send_whatsapp_message


class WhatsAppPreferenceView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        pref, _ = UserWhatsAppPreference.objects.get_or_create(
            user=request.user,
            defaults={
                "phone": None,
                "is_verified": False,
                "is_enabled": False,
            },
        )

        return Response({
            "success": True,
            "data": UserWhatsAppPreferenceSerializer(pref).data,
        })


class SendWhatsAppOTPView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = SendWhatsAppOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        pref, _ = UserWhatsAppPreference.objects.get_or_create(
            user=request.user,
            defaults={
                "phone": None,
                "is_verified": False,
                "is_enabled": False,
            },
        )

        phone = serializer.validated_data.get("phone")

        if phone:
            try:
                pref.phone = normalize_whatsapp_number(phone)
            except ValueError as exc:
                return Response({
                    "success": False,
                    "message": "Invalid phone number.",
                    "errors": {"phone": [str(exc)]},
                }, status=status.HTTP_400_BAD_REQUEST)

            pref.is_verified = False
            pref.is_enabled = False

        if not pref.phone:
            return Response({
                "success": False,
                "message": "Phone number is required.",
            }, status=status.HTTP_400_BAD_REQUEST)

        otp = str(random.randint(100000, 999999))

        pref.otp_code = otp
        pref.otp_expires_at = timezone.now() + timezone.timedelta(minutes=10)
        pref.last_error = None
        pref.save(update_fields=[
            "phone",
            "is_verified",
            "is_enabled",
            "otp_code",
            "otp_expires_at",
            "last_error",
            "updated_at",
        ])

        try:
            send_whatsapp_message(
                phone=pref.phone,
                message=f"Your WhatsApp verification code is: {otp}",
                user=request.user,
                metadata={"source": "whatsapp_otp"},
            )

            return Response({
                "success": True,
                "message": "Verification code sent to WhatsApp.",
                "data": {
                    "phone": pref.phone,
                    "expires_in_minutes": 10,
                },
            })

        except Exception as exc:
            pref.is_verified = False
            pref.is_enabled = False
            pref.last_error = str(exc)
            pref.save(update_fields=[
                "is_verified",
                "is_enabled",
                "last_error",
                "updated_at",
            ])

            return Response({
                "success": False,
                "message": "Could not send WhatsApp verification code.",
                "errors": {"detail": [str(exc)]},
            }, status=status.HTTP_400_BAD_REQUEST)


class VerifyWhatsAppOTPView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = VerifyWhatsAppOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        pref = UserWhatsAppPreference.objects.filter(user=request.user).first()

        if not pref:
            return Response({
                "success": False,
                "message": "WhatsApp preference not found.",
            }, status=status.HTTP_404_NOT_FOUND)

        if not pref.otp_code or not pref.otp_expires_at:
            return Response({
                "success": False,
                "message": "Please request a verification code first.",
            }, status=status.HTTP_400_BAD_REQUEST)

        if pref.otp_expires_at < timezone.now():
            return Response({
                "success": False,
                "message": "Verification code expired.",
            }, status=status.HTTP_400_BAD_REQUEST)

        if pref.otp_code != serializer.validated_data["otp_code"]:
            return Response({
                "success": False,
                "message": "Invalid verification code.",
            }, status=status.HTTP_400_BAD_REQUEST)

        pref.is_verified = True
        pref.is_enabled = True
        pref.otp_code = None
        pref.otp_expires_at = None
        pref.last_error = None
        pref.save(update_fields=[
            "is_verified",
            "is_enabled",
            "otp_code",
            "otp_expires_at",
            "last_error",
            "updated_at",
        ])

        return Response({
            "success": True,
            "message": "WhatsApp verified and notifications enabled.",
            "data": UserWhatsAppPreferenceSerializer(pref).data,
        })


class ToggleWhatsAppNotificationView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ToggleWhatsAppNotificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        pref = UserWhatsAppPreference.objects.filter(user=request.user).first()

        if not pref:
            return Response({
                "success": False,
                "message": "WhatsApp preference not found.",
            }, status=status.HTTP_404_NOT_FOUND)

        is_enabled = serializer.validated_data["is_enabled"]

        if is_enabled and not pref.is_verified:
            return Response({
                "success": False,
                "message": "Please verify your WhatsApp number first.",
            }, status=status.HTTP_400_BAD_REQUEST)

        pref.is_enabled = is_enabled
        pref.save(update_fields=["is_enabled", "updated_at"])

        return Response({
            "success": True,
            "message": "WhatsApp notification preference updated.",
            "data": UserWhatsAppPreferenceSerializer(pref).data,
        })


class SendWhatsAppTestView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = SendWhatsAppTestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        pref = UserWhatsAppPreference.objects.filter(user=request.user).first()

        if not pref or not pref.phone:
            return Response({
                "success": False,
                "message": "Please add a WhatsApp phone number first.",
            }, status=status.HTTP_400_BAD_REQUEST)

        if not pref.is_verified or not pref.is_enabled:
            return Response({
                "success": False,
                "message": "Please verify and enable WhatsApp notifications first.",
            }, status=status.HTTP_400_BAD_REQUEST)

        try:
            log = send_whatsapp_message(
                phone=pref.phone,
                message=serializer.validated_data["message"],
                user=request.user,
                metadata={"source": "manual_test"},
            )

            return Response({
                "success": True,
                "message": "WhatsApp test message sent successfully.",
                "data": {
                    "id": str(log.id),
                    "status": log.status,
                    "twilio_sid": log.twilio_sid,
                },
            })

        except Exception as exc:
            UserWhatsAppPreference.objects.filter(user=request.user).update(
                is_enabled=False,
                last_error=str(exc),
            )

            return Response({
                "success": False,
                "message": "WhatsApp test message failed. Notifications disabled.",
                "errors": {"detail": [str(exc)]},
            }, status=status.HTTP_400_BAD_REQUEST)


class TwilioWhatsAppStatusCallbackView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        message_sid = request.data.get("MessageSid")
        message_status = request.data.get("MessageStatus")
        error_code = request.data.get("ErrorCode")
        error_message = request.data.get("ErrorMessage")

        log = WhatsAppNotificationLog.objects.filter(twilio_sid=message_sid).first()

        if log:
            if message_status in ["delivered", "read", "sent", "queued"]:
                log.status = NotificationStatusChoices.SENT
                log.error_message = None

            elif message_status in ["failed", "undelivered"]:
                log.status = NotificationStatusChoices.FAILED
                log.error_message = error_message or f"Twilio error code: {error_code}"

                if log.user:
                    UserWhatsAppPreference.objects.filter(user=log.user).update(
                        is_enabled=False,
                        last_error=log.error_message,
                    )

            log.save(update_fields=["status", "error_message"])

        return Response({"success": True})