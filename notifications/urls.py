from django.urls import path
from .views import (
    WhatsAppPreferenceView,
    SendWhatsAppOTPView,
    VerifyWhatsAppOTPView,
    ToggleWhatsAppNotificationView,
    SendWhatsAppTestView,
    TwilioWhatsAppStatusCallbackView,
)

urlpatterns = [
    path("whatsapp/preference/", WhatsAppPreferenceView.as_view()),
    path("whatsapp/send-otp/", SendWhatsAppOTPView.as_view()),
    path("whatsapp/verify-otp/", VerifyWhatsAppOTPView.as_view()),
    path("whatsapp/toggle/", ToggleWhatsAppNotificationView.as_view()),
    path("whatsapp/test/", SendWhatsAppTestView.as_view()),
    path("whatsapp/status-callback/", TwilioWhatsAppStatusCallbackView.as_view()),
]