from django.shortcuts import render

# Create your views here.
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.response import Response
from django.contrib.auth import update_session_auth_hash
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from profiles.models import Profile
from profiles.serializers import ProfileDetailSerializer, ProfileUpdateSerializer,ChangePasswordSerializer

from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.tokens import AccessToken

class ProfileView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    def get_object(self, request):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        return profile

    def get(self, request):
        try:
            profile = self.get_object(request)
            serializer = ProfileDetailSerializer(profile)

            return Response(
                {
                    "message": "Profile fetched successfully.",
                    "data": serializer.data,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response(
                {
                    "message": "Something went wrong while fetching profile.",
                    "error": str(e),
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def patch(self, request):
        try:
                profile = self.get_object(request)

                serializer = ProfileUpdateSerializer(
                    profile,
                    data=request.data,
                    partial=True
                )

                if not serializer.is_valid():
                    return Response(
                        {
                            "message": "Profile update failed.",
                            "errors": serializer.errors,
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                serializer.save()

                response_serializer = ProfileDetailSerializer(profile)

                # ✅ ONLY ACCESS TOKEN (no refresh, no helper function)
                access_token = str(AccessToken.for_user(request.user))

                return Response(
                    {
                        "message": "Profile updated successfully.",
                        "data": response_serializer.data,
                        "access_token": access_token,  # 👈 ONLY THIS
                    },
                    status=status.HTTP_200_OK,
                )

        except Exception as e:
                return Response(
                    {
                        "message": "Something went wrong while updating profile.",
                        "error": str(e),
                    },
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )

# change password views
class ChangePasswordView(generics.GenericAPIView):
    serializer_class = ChangePasswordSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(
            data=request.data,
            context={"request": request}
        )

        if not serializer.is_valid():
            return Response(
                {
                    "message": "Password change failed.",
                    "errors": serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            user = serializer.save()

            # Keep user logged in after password change
            update_session_auth_hash(request, user)

            return Response(
                {
                    "message": "Password changed successfully."
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response(
                {
                    "message": "Something went wrong while changing password.",
                    "error": str(e),
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )