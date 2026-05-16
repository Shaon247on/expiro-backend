# notifications/services.py

from django.conf import settings
from django.utils import timezone
from twilio.rest import Client

from .models import WhatsAppNotificationLog, NotificationStatusChoices


def normalize_whatsapp_number(phone: str) -> str:
    phone = (phone or "").strip()

    if not phone:
        raise ValueError("Phone number is required.")

    if phone.startswith("whatsapp:"):
        return phone

    if not phone.startswith("+"):
        raise ValueError("Phone number must include country code, example: +88017XXXXXXXX")

    return f"whatsapp:{phone}"


def send_whatsapp_message(*, phone: str, message: str, user=None, metadata=None):
    to_number = normalize_whatsapp_number(phone)

    log = WhatsAppNotificationLog.objects.create(
        user=user,
        phone=to_number,
        message=message,
        metadata=metadata or {},
    )

    try:
        client = Client(
            settings.TWILIO_ACCOUNT_SID,
            settings.TWILIO_AUTH_TOKEN,
        )

        response = client.messages.create(
            from_=settings.TWILIO_WHATSAPP_FROM,
            to=to_number,
            body=message,
            status_callback=metadata.get("status_callback") if metadata else None,
        )

        log.status = NotificationStatusChoices.SENT
        log.twilio_sid = response.sid
        log.sent_at = timezone.now()
        log.save(update_fields=["status", "twilio_sid", "sent_at"])

        return log

    except Exception as exc:
        log.status = NotificationStatusChoices.FAILED
        log.error_message = str(exc)
        log.save(update_fields=["status", "error_message"])
        raise