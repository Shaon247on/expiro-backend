
import logging
import random
import requests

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


def _send_tem_email(to_email, subject, html_content):
    """
    Send email via Scaleway Transactional Email HTTP API.
    Uses HTTPS (port 443) — not SMTP — so it works even when
    VPS providers block outbound SMTP ports (25, 465, 587).
    """
    api_key = settings.SCALEWAY_TEM_API_KEY
    project_id = settings.SCALEWAY_PROJECT_ID
    region = settings.SCALEWAY_TEM_REGION
    from_email = settings.TEM_FROM_EMAIL
    from_name = settings.TEM_FROM_NAME

    url = f"https://api.scaleway.com/transactional-email/v1alpha1/regions/{region}/emails"

    payload = {
        "project_id": project_id,
        "from": {
            "email": from_email,
            "name": from_name,
        },
        "to": [{"email": to_email}],
        "subject": subject,
        "html": html_content,
        "text": strip_tags(html_content),
    }

    headers = {
        "X-Auth-Token": api_key,
        "Content-Type": "application/json",
    }

    response = requests.post(url, json=payload, headers=headers, timeout=30)
    response.raise_for_status()  # raises HTTPError for 4xx/5xx
    return response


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
        _send_tem_email(to_email, subject, html_content)
        logger.info("OTP email sent to %s", to_email)
        return True
    except requests.exceptions.HTTPError as exc:
        body = exc.response.text if exc.response is not None else "N/A"
        print(f"[TEM ERROR] {exc} | Body: {body}")
        logger.exception("TEM API HTTP error sending OTP to %s: %s | Response: %s",
                         to_email, exc, body)
        return False
    except requests.exceptions.RequestException as exc:
        logger.exception("TEM API request error sending OTP to %s: %s", to_email, exc)
        return False
    except Exception as exc:
        logger.exception("Unexpected error sending OTP to %s: %s", to_email, exc)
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
        _send_tem_email(to_email, subject, html_content)
        logger.info("Staff invite email sent to %s", to_email)
        return True
    except requests.exceptions.HTTPError as exc:
        logger.exception("TEM API HTTP error sending invite to %s: %s | Response: %s",
                         to_email, exc, exc.response.text if exc.response else "N/A")
        return False
    except requests.exceptions.RequestException as exc:
        logger.exception("TEM API request error sending invite to %s: %s", to_email, exc)
        return False
    except Exception as exc:
        logger.exception("Unexpected error sending invite to %s: %s", to_email, exc)
        return False