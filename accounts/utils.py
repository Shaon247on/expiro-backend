
import logging
import random

from django.conf import settings
from django.utils.html import strip_tags
from rest_framework_simplejwt.tokens import RefreshToken

logger = logging.getLogger(__name__)


def get_tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
    }


def generate_otp():
    return str(random.randint(100000, 999999))


def _send_smtp_email(to_email, subject, html_content):
    """
    Send email via the configured SMTP backend (EMAIL_* settings).
    Falls back to plain text if HTML is not supported by the server.
    """
    from django.core.mail import EmailMultiAlternatives

    message = EmailMultiAlternatives(
        subject=subject,
        body=strip_tags(html_content),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[to_email],
    )
    message.attach_alternative(html_content, "text/html")
    message.send(fail_silently=False)


def send_otp_email(to_email, otp_code, name="User", subject="🔐 Your OTP Code for Verification"):
    print(f"Preparing to send OTP email to {to_email} with code {otp_code}")
    print(f"Email subject: {subject}")

    html_content = f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;margin:20px auto;
                border:1px solid #e2e2e2;padding:20px;border-radius:10px;background-color:#f9f9f9;">
        <h2 style="color:#2c3e50;">Hello {name} 👋,</h2>
        <p style="font-size:16px;color:#333;">
            Your One-Time Password (OTP) is:
        </p>
        <div style="text-align:center;margin:20px 0;">
            <span style="display:inline-block;background-color:#007bff;color:#fff;
                        font-size:24px;font-weight:bold;padding:10px 20px;border-radius:8px;">
                {otp_code}
            </span>
        </div>
        <p style="font-size:14px;color:#555;">
            This OTP is valid for <strong>5 minutes</strong>. Do not share it with anyone.
        </p>
        <hr style="margin:30px 0;border:none;border-top:1px solid #ddd;">
        <p style="font-size:13px;color:#888;text-align:center;">
            If you did not request this code, please ignore this email.
        </p>
    </div>
    """

    try:
        _send_smtp_email(to_email, subject, html_content)
        logger.info("OTP email sent to %s", to_email)
        return True
    except Exception as exc:
        print(f"[EMAIL ERROR] Failed to send OTP to {to_email}: {exc}")
        logger.exception("SMTP error sending OTP to %s: %s", to_email, exc)
        return False



def send_staff_invite_email(to_email, name, token):
    invite_url = f"https://expiro.fr/accept-invite?token={token}"

    subject = "You have been invited to Expiro Technology"
    html_content = f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;margin:20px auto;
                border:1px solid #e2e2e2;padding:24px;border-radius:10px;background:#f9f9f9;">
        <h2 style="color:#2c3e50;">Hello {name} 👋,</h2>
        <p style="font-size:16px;color:#333;">
            You have been invited to join <strong>Expiro Technology</strong> as a staff member.
        </p>
        <p style="font-size:16px;color:#333;">
            Click the button below to accept the invitation and set your password.
        </p>

        <div style="text-align:center;margin:30px 0;">
            <a href="{invite_url}"
               style="background:#007bff;color:#ffffff;text-decoration:none;padding:12px 24px;
                      border-radius:8px;display:inline-block;font-weight:bold;">
               Accept Invite
            </a>
        </div>

        <p style="font-size:14px;color:#555;">
            This invitation link will expire in <strong>48 hours</strong>.
        </p>

        <p style="font-size:13px;color:#888;">
            If the button does not work, copy and paste this link into your browser:
        </p>
        <p style="font-size:13px;color:#444;word-break:break-all;">{invite_url}</p>
    </div>
    """
    try:
        _send_smtp_email(to_email, subject, html_content)
        logger.info("Staff invite email sent to %s", to_email)
        return True
    except Exception as exc:
        print(f"[EMAIL ERROR] Failed to send invite to {to_email}: {exc}")
        logger.exception("SMTP error sending invite to %s: %s", to_email, exc)
        return False