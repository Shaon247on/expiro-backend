from django.db import transaction
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework_simplejwt.authentication import JWTAuthentication
from .serializers import SignupSerializer, LoginSerializer, ResetPasswordSerializer,ResendOTPSerializer
from django.utils import timezone
from accounts.models import User, OTP
from accounts.utils import generate_otp, send_otp_email, get_tokens_for_user
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from rest_framework_simplejwt.views import TokenRefreshView
from rest_framework.exceptions import ValidationError as DRFValidationError
from accounts.serializers import CustomTokenRefreshSerializer
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView
from django.core import signing
from django.core.signing import BadSignature, SignatureExpired
import logging
from rest_framework.exceptions import ValidationError
from django.db.models import Q
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.pagination import PageNumberPagination
from accounts.models import StaffInvitation, User
from accounts.enums import RoleChoices
from .permissions import IsAdminOnly
from .serializers import (
    AcceptStaffInviteSerializer,
    CreateStaffInviteSerializer,
    StaffListSerializer,
)
from subscriptions.limits import check_limit
from notifications.models import UserWhatsAppPreference
from notifications.services import normalize_whatsapp_number
logger = logging.getLogger(__name__)
import logging
from django.db import models
from rest_framework import generics, status
from django.core import signing
from django.core.signing import BadSignature, SignatureExpired
from rest_framework.views import APIView
from rest_framework import status
import uuid
from accounts.serializers import AcceptStaffInviteSerializer
from accounts.permissions import IsAdminOrSuperAdmin
from accounts.serializers import CreateStaffInviteSerializer,LoginUserSerializer
from accounts.enums import RoleChoices
from accounts.models import NotificationPreference
from accounts.serializers import (
    NotificationPreferenceSerializer,
    NotificationPreferenceDetailSerializer,
)
from django.db.models import Q
import threading
from accounts.serializers import (
    StaffListSerializer,
    StaffBanSerializer,
    StaffRemoveSerializer,
)
from subscriptions.models import Plan, Subscription
from subscriptions.models import Subscription
from django.utils import timezone
from datetime import timedelta


class SignupView(generics.GenericAPIView):
    serializer_class = SignupSerializer
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data
        email = data["email"].strip().lower()

        with transaction.atomic():

            existing_user = User.objects.filter(email__iexact=email).first()
            if existing_user:
                if existing_user.is_active:
                    return Response(
                        {"detail": "User with this email already exists."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                else:
                    existing_user.delete()

            OTP.objects.filter(email__iexact=email).delete()

            otp_code = generate_otp()

            # ✅ CREATE USER
            user = User.objects.create_user(
                email=email,
                name=data["name"],
                password=data["password"],
                phone=data.get("phone"),
                role=data["role"],
                shop_category=data.get("shop_category"),
                is_active=False,
            )

            # ✅ GET FREE PLAN
            free_plan = Plan.objects.filter(
                plan_type=Plan.PLAN_FREE,
                is_active=True
            ).first()

            if not free_plan:
                raise Exception("Free plan not configured in database")

            # ✅ CREATE SUBSCRIPTION
            Subscription.objects.create(
                user=user,
                plan=free_plan,
                billing_cycle=Subscription.BILLING_MONTHLY,
                status=Subscription.STATUS_ACTIVE,
                started_at=timezone.now(),
                expires_at=timezone.now() + timedelta(days=365 * 10),  # long free access
                auto_renew=False,
            )

            # OTP create
            OTP.objects.create(
                user=user,
                email=email,
                code=otp_code,
            )

        # WhatsApp preference
        if user.phone:
            try:
                UserWhatsAppPreference.objects.get_or_create(
                    user=user,
                    defaults={
                        "phone": normalize_whatsapp_number(user.phone),
                        "is_verified": False,
                        "is_enabled": False,
                    },
                )
            except Exception as exc:
                print("WhatsApp preference create failed:", str(exc))

        # send OTP async
        threading.Thread(
            target=send_otp_email,
            args=(email, otp_code, data["name"]),
            daemon=True,
        ).start()

        return Response(
            {"detail": f"Verification OTP sent to {email}."},
            status=status.HTTP_200_OK,
        )


# login updated

class LoginView(generics.GenericAPIView):
    serializer_class = LoginSerializer
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request, *args, **kwargs):
        try:
            serializer = self.get_serializer(data=request.data)

            if not serializer.is_valid():
                return Response(
                    {
                        "success": False,
                        "message": "Login failed.",
                        "errors": serializer.errors,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            auth_user = serializer.validated_data["user"]

            try:
                user = User.objects.select_related("profile").get(id=auth_user.id)
            except User.DoesNotExist:
                return Response(
                    {
                        "success": False,
                        "message": "User not found.",
                        "errors": {"detail": ["User does not exist."]},
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )
  
            if not user.is_active:
                return Response(
                    {
                        "success": False,
                        "message": "Please verify your email first.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )


            user_data = LoginUserSerializer(user, context={"request": request}).data

            # NORMAL LOGIN (ALL USERS INCLUDING SUPER ADMIN)
            try:
                tokens = get_tokens_for_user(user)
                User.objects.filter(id=user.id).update(last_login=timezone.now())

                return Response(
                    {
                        "success": True,
                        "message": "Login successful.",
                        "token": tokens,
                        "user": user_data,
                    },
                    status=status.HTTP_200_OK,
                )
            except Exception as e:
                return Response(
                    {
                        "success": False,
                        "message": "Token generation failed.",
                        "errors": {"detail": str(e)},
                    },
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )

        except Exception as e:
            logger.exception(e)
            return Response(
                {
                    "success": False,
                    "message": "Something went wrong while sending the invitation.",
                    "errors": {"detail": str(e)},
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# verify email
class VerifyOTPView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = str(request.data.get("email") or "").strip().lower()
        otp = str(request.data.get("otp") or "").strip()

        if not email or not otp:
            return Response(
                {"detail": "Email and OTP are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        logger.info("VerifyOTPView called | email=%s", email)

        try:
            with transaction.atomic():
                otp_obj = (
                    OTP.objects.select_for_update()
                    .filter(email__iexact=email, code=otp)
                    .order_by("-created_at")
                    .first()
                )

                if not otp_obj:
                    return Response(
                        {"detail": "Invalid OTP."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                if otp_obj.is_expired():
                    otp_obj.delete()
                    return Response(
                        {"detail": "OTP expired."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                user = User.objects.filter(email__iexact=email).first()
                if not user:
                    return Response(
                        {"detail": "User not found. Please register again."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                if not user.is_active:
                    user.is_active = True
                    user.save(update_fields=['is_active'])

                OTP.objects.filter(email__iexact=email).delete()

        except Exception:
            logger.exception("Unexpected error during OTP verification")
            return Response(
                {"detail": "Something went wrong while verifying OTP."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        # =========================
        # FIX: FETCH SUBSCRIPTION PLAN
        # =========================
        subscription = (
            Subscription.objects
            .select_related("plan")
            .filter(user=user)
            .first()
        )

        plan_type = (
            subscription.plan.plan_type
            if subscription and subscription.plan
            else None
        )

        refresh = RefreshToken.for_user(user)

        return Response(
            {
                "detail": "OTP verified successfully.",
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "name": user.name,
                    "role": user.role,
                    "plan_type": plan_type,
                },
            },
            status=status.HTTP_201_CREATED,
        )

# admin verification
class VerifyAdminOTPView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get("email")
        otp = request.data.get("otp")

        user = User.objects.filter(email=email).first()

        if not user:
            return Response({"detail": "User not found"}, status=404)

        otp_obj = OTP.objects.filter(user=user, code=otp).first()

        if not otp_obj:
            return Response({"detail": "Invalid OTP"}, status=400)

        if otp_obj.is_expired():
            otp_obj.delete()
            return Response({"detail": "OTP expired"}, status=400)

        otp_obj.delete()

        tokens = get_tokens_for_user(user)

        return Response({
            "message": "Admin login successful",
            "token": tokens,
        })



# resend otp
class ResendOTPView(generics.GenericAPIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = str(request.data.get("email") or "").strip().lower()

        if not email:
            return Response({"detail": "Email is required."}, status=400)

        user = User.objects.filter(email__iexact=email).first()
        if not user:
            return Response({"detail": "User not found."}, status=404)

        OTP.objects.filter(user=user).delete()

        otp_code = generate_otp()
        OTP.objects.create(user=user, email=user.email, code=str(otp_code))

        send_otp_email(user.email, str(otp_code), user.name)

        return Response({"detail": "OTP resent successfully"}, status=200)




# FORGOT PASSWORD - SEND OTP
class ForgotPasswordOTPView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get("email")

        user = User.objects.filter(email=email).first()

        if not user:
            return Response({"detail": "User not found"}, status=404)

        OTP.objects.filter(user=user).delete()

        otp_code = generate_otp()
        OTP.objects.create(user=user, code=otp_code)

        send_otp_email(email, otp_code)

        return Response({"detail": "OTP sent"})





class VerifyForgotOTPView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get("email")
        otp = request.data.get("otp")

        if not email or not otp:
            return Response(
                {"detail": "Email and OTP are required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        user = User.objects.filter(email__iexact=email).first()
        if not user:
            return Response(
                {"detail": "User not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        otp_obj = OTP.objects.filter(user=user, code=otp).order_by("-created_at").first()

        if not otp_obj:
            return Response(
                {"detail": "Invalid OTP."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if otp_obj.is_expired():
            otp_obj.delete()
            return Response(
                {"detail": "OTP expired."},
                status=status.HTTP_400_BAD_REQUEST
            )


        reset_token = signing.dumps(
            {
                "user_id": str(user.id),
                "email": user.email,
                "purpose": "password_reset",
            },
            salt="password-reset",
        )
        print("received token:", repr(reset_token))
        otp_obj.delete()

        return Response(
            {
                "detail": "OTP verified successfully.",
                "reset_token": reset_token,
            },
            status=status.HTTP_200_OK
        )




class ResetPasswordView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        token = request.data.get("reset_token")
        new_password = request.data.get("new_password")
        confirm_password = request.data.get("confirm_password")

        if not token or not new_password or not confirm_password:
            return Response(
                {"detail": "reset_token, new_password and confirm_password are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if new_password != confirm_password:
            return Response(
                {"detail": "Passwords do not match."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            payload = signing.loads(token, salt="password-reset", max_age=600)
        except SignatureExpired:
            return Response(
                {"detail": "Reset token expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except BadSignature:
            return Response(
                {"detail": "Invalid reset token."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            user_id = uuid.UUID(payload["user_id"])
            email = payload["email"]
        except (KeyError, ValueError, TypeError):
            return Response(
                {"detail": "Invalid token payload."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = User.objects.filter(id=user_id, email__iexact=email).first()
        if not user:
            return Response(
                {"detail": "User not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        user.set_password(new_password)
        user.save()

        return Response(
            {"detail": "Password reset successful."},
            status=status.HTTP_200_OK,
        )

class CustomTokenRefreshView(TokenRefreshView):
    permission_classes = [AllowAny]
    serializer_class = CustomTokenRefreshSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                {
                    "message": "Token refresh failed.",
                    "errors": serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "message": "Access token refreshed successfully.",
                "data": serializer.validated_data,
            },
            status=status.HTTP_200_OK,
        )



# class CreateStaffInviteView(generics.GenericAPIView):
#     serializer_class = CreateStaffInviteSerializer
#     permission_classes = [IsAdminOrSuperAdmin]

#     def post(self, request, *args, **kwargs):
#         serializer = self.get_serializer(
#             data=request.data,
#             context={"request": request}
#         )

#         try:
#             serializer.is_valid(raise_exception=True)

#             with transaction.atomic():
#                 user = serializer.save()

#             return Response(
#                 {
#                     "success": True,
#                     "message": "Staff invitation sent successfully.",
#                     "data": {
#                         "id": user.id,
#                         "name": user.name,
#                         "email": user.email,
#                         "phone": user.phone,
#                         "role": user.role,
#                     }
#                 },
#                 status=status.HTTP_201_CREATED,
#             )

#         except ValidationError as e:
#             return Response(
#                 {
#                     "success": False,
#                     "message": "Validation failed.",
#                     "errors": e.detail,
#                 },
#                 status=status.HTTP_400_BAD_REQUEST,
#             )

#         except Exception:
#             logger.exception("Unexpected error while creating staff invitation.")
#             return Response(
#                 {
#                     "success": False,
#                     "message": "Something went wrong while sending the invitation.",
#                 },
#                 status=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             )

class CreateStaffInviteView(generics.GenericAPIView):
    serializer_class = CreateStaffInviteSerializer
    permission_classes = [IsAdminOrSuperAdmin]

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(
            data=request.data,
            context={"request": request}
        )

        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            user = serializer.save()

        return Response(
            {
                "success": True,
                "message": "Staff invitation sent successfully.",
                "data": {
                    "id": user.id,
                    "name": user.name,
                    "email": user.email,
                    "phone": user.phone,
                    "role": user.role,
                }
            },
            status=status.HTTP_201_CREATED,
        )

class AcceptStaffInviteView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request, *args, **kwargs):
        serializer = AcceptStaffInviteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        return Response(
            {
                "success": True,
                "message": "Invitation accepted successfully.",
                "data": {
                    "email": user.email,
                },
            },
            status=status.HTTP_200_OK,
        )



class ValidateStaffInviteView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, *args, **kwargs):
        token = request.query_params.get("token", "").strip()

        if not token:
            return Response(
                {"detail": "Token is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            token_uuid = uuid.UUID(token)
        except ValueError:
            return Response(
                {"detail": "Invalid invitation token format."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        invitation = (
            StaffInvitation.objects
            .select_related("user")
            .filter(token=token_uuid)
            .first()
        )

        if not invitation:
            return Response(
                {"detail": "Invalid invitation token."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if invitation.is_used:
            return Response(
                {"detail": "This invitation has already been used."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if invitation.is_expired():
            return Response(
                {"detail": "This invitation token has expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "success": True,
                "message": "Invitation token is valid.",
                "data": {
                    "email": invitation.user.email,
                    "expires_at": invitation.expires_at,
                },
            },
            status=status.HTTP_200_OK,
        )


class StaffPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100


class StaffListView(generics.GenericAPIView):
    permission_classes = [IsAdminOnly]
    serializer_class = StaffListSerializer
    pagination_class = StaffPagination

    def get_queryset(self):
        queryset = (
            User.objects.filter(
                role=RoleChoices.STAFF,
                staff_invitation__invited_by=self.request.user,
                staff_invitation__is_used=True,
                staff_invitation__accepted_at__isnull=False,
            )
            .select_related("profile", "staff_invitation", "staff_invitation__invited_by")
            .order_by("-date_joined")
        )

        search = (self.request.query_params.get("search") or "").strip()

        if search:
            queryset = queryset.filter(
                Q(name__icontains=search)
                | Q(email__icontains=search)
                | Q(phone__icontains=search)
            )

        is_active = self.request.query_params.get("is_active")

        if is_active is not None:
            value = is_active.strip().lower()
            if value == "true":
                queryset = queryset.filter(is_active=True)
            elif value == "false":
                queryset = queryset.filter(is_active=False)

        return queryset

    def get(self, request, *args, **kwargs):
        queryset = self.get_queryset()

        search = (request.query_params.get("search") or "").strip()
        is_active = request.query_params.get("is_active")

        if search:
            queryset = queryset.filter(
                Q(name__icontains=search)
                | Q(email__icontains=search)
                | Q(phone__icontains=search)
            )

        if is_active is not None:
            value = is_active.strip().lower()
            if value == "true":
                queryset = queryset.filter(is_active=True)
            elif value == "false":
                queryset = queryset.filter(is_active=False)

        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page, many=True, context={"request": request})

        return self.get_paginated_response(
            {
                "success": True,
                "message": "Staff list fetched successfully.",
                "data": serializer.data,
            }
        )


# staff ban
class StaffBanView(generics.GenericAPIView):
    permission_classes = [IsAdminOnly]
    serializer_class = StaffBanSerializer

    def patch(self, request, pk):
        try:
            staff = User.objects.filter(pk=pk, role=RoleChoices.STAFF).first()

            if not staff:
                return Response(
                    {"message": "Staff user not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            serializer = self.get_serializer(data=request.data)
            if not serializer.is_valid():
                return Response(
                    {
                        "message": "Staff status update failed.",
                        "errors": serializer.errors,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            staff.is_active = serializer.validated_data["is_active"]
            staff.save(update_fields=["is_active"])

            action_text = "unbanned" if staff.is_active else "banned"

            return Response(
                {
                    "message": f"Staff {action_text} successfully.",
                    "data": {
                        "id": staff.id,
                        "name": staff.name,
                        "email": staff.email,
                        "is_active": staff.is_active,
                    },
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {
                    "message": "Something went wrong while updating staff status.",
                    "error": str(e),
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# staff remove

class StaffRemoveView(generics.GenericAPIView):
    permission_classes = [IsAdminOnly]

    def delete(self, request, pk):
        try:
            staff = User.objects.filter(
                pk=pk,
                role=RoleChoices.STAFF,
                staff_invitation__invited_by=request.user 
            ).first()

            if not staff:
                return Response(
                    {"message": "Staff user not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            with transaction.atomic():
                staff.delete()

            return Response(
                {"message": "Staff removed successfully."},
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {
                    "message": "Something went wrong while removing staff.",
                    "error": str(e),
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# notification preference
class NotificationPreferenceView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, request):
        preference, _ = NotificationPreference.objects.get_or_create(user=request.user)
        return preference

    def get(self, request):
        try:
            preference = self.get_object(request)
            serializer = NotificationPreferenceDetailSerializer(preference)

            return Response(
                {
                    "message": "Notification preferences fetched successfully.",
                    "data": serializer.data,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response(
                {
                    "message": "Something went wrong while fetching notification preferences.",
                    "error": str(e),
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def patch(self, request):
        try:
            preference = self.get_object(request)
            serializer = NotificationPreferenceSerializer(
                preference,
                data=request.data,
                partial=True
            )

            if not serializer.is_valid():
                return Response(
                    {
                        "message": "Notification preference update failed.",
                        "errors": serializer.errors,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            serializer.save()

            response_serializer = NotificationPreferenceDetailSerializer(preference)

            return Response(
                {
                    "message": "Notification preferences updated successfully.",
                    "data": response_serializer.data,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response(
                {
                    "message": "Something went wrong while updating notification preferences.",
                    "error": str(e),
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )