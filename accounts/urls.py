from django.urls import path
from .views import (
    SignupView,
    LoginView,
    VerifyOTPView,
    VerifyAdminOTPView,
    ResendOTPView,
    ForgotPasswordOTPView,
    VerifyForgotOTPView,
    ResetPasswordView,
    CreateStaffInviteView,
    AcceptStaffInviteView,
    ValidateStaffInviteView,
    NotificationPreferenceView,
    StaffListView,
    StaffBanView,
    StaffRemoveView,
    # CheckTokenView,
    CustomTokenRefreshView

    

)

urlpatterns = [
    # path("signup/", SignupView.as_view(), name="signup"),
    path("signup/", SignupView.as_view(), name="signup"),
    path("login/", LoginView.as_view()),

    path("verify-otp/", VerifyOTPView.as_view()),
    path("verify-admin-otp/", VerifyAdminOTPView.as_view()),

    path("resend-otp/", ResendOTPView.as_view()),

    path("forgot-password/", ForgotPasswordOTPView.as_view()),
    path("verify-forgot-otp/", VerifyForgotOTPView.as_view()),
    path("reset-password/", ResetPasswordView.as_view()),

    # path('check/token/', CheckTokenView.as_view(), name='check-token'),
    path('refresh/token/', CustomTokenRefreshView.as_view(), name='refresh-token'),

    # staff
    path("staff/invite/", CreateStaffInviteView.as_view(), name="staff-invite"),
    path("staff/invite/validate/", ValidateStaffInviteView.as_view(), name="staff-invite-validate"),
    path("staff/invite/accept/", AcceptStaffInviteView.as_view(), name="staff-invite-accept"),
    path("staff/", StaffListView.as_view(), name="staff-list"),
    path("staff/<uuid:pk>/ban/", StaffBanView.as_view(), name="staff-ban"),
    path("staff/<uuid:pk>/remove/", StaffRemoveView.as_view(), name="staff-remove"),

    path(
        "notification-preferences/",
        NotificationPreferenceView.as_view(),
        name="notification-preferences",
    ),

]
