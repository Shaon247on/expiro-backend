from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, NotAuthenticated
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError


# def custom_exception_handler(exc, context):
#     if isinstance(exc, (InvalidToken, TokenError, AuthenticationFailed, NotAuthenticated)):
#         return Response(
#             {
#                 "success": False,
#                 "message": "Authentication failed.",
#                 "errors": {
#                     "detail": "Invalid or expired token."
#                 },
#             },
#             status=status.HTTP_401_UNAUTHORIZED,
#         )

#     if isinstance(exc, DjangoValidationError):
#         text = str(exc)
#         if "valid UUID" in text:
#             return Response(
#                 {
#                     "success": False,
#                     "message": "Authentication failed.",
#                     "errors": {
#                         "detail": "Invalid or expired token."
#                     },
#                 },
#                 status=status.HTTP_401_UNAUTHORIZED,
#             )

#         return Response(
#             {
#                 "success": False,
#                 "message": "Validation failed.",
#                 "errors": exc.message_dict if hasattr(exc, "message_dict") else {
#                     "detail": exc.messages if hasattr(exc, "messages") else [text]
#                 },
#             },
#             status=status.HTTP_400_BAD_REQUEST,
#         )

#     response = exception_handler(exc, context)

#     if response is not None:
#         return Response(
#             {
#                 "success": False,
#                 "message": "Request failed.",
#                 "errors": response.data,
#             },
#             status=response.status_code,
#         )

#     return Response(
#         {
#             "success": False,
#             "message": "Something went wrong.",
#             "errors": {
#                 "detail": "Internal server error."
#             },
#         },
#         status=status.HTTP_500_INTERNAL_SERVER_ERROR,
#     )

import traceback

def custom_exception_handler(exc, context):

    if isinstance(exc, (InvalidToken, TokenError, AuthenticationFailed, NotAuthenticated)):
        return Response(
            {
                "success": False,
                "message": "Authentication failed.",
                "errors": {
                    "detail": "Invalid or expired token."
                },
            },
            status=status.HTTP_401_UNAUTHORIZED,
        )

    if isinstance(exc, DjangoValidationError):
        text = str(exc)

        if "valid UUID" in text:
            return Response(
                {
                    "success": False,
                    "message": "Authentication failed.",
                    "errors": {
                        "detail": "Invalid or expired token."
                    },
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        return Response(
            {
                "success": False,
                "message": "Validation failed.",
                "errors": (
                    exc.message_dict
                    if hasattr(exc, "message_dict")
                    else {
                        "detail": (
                            exc.messages
                            if hasattr(exc, "messages")
                            else [text]
                        )
                    }
                ),
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    response = exception_handler(exc, context)

    if response is not None:
        return Response(
            {
                "success": False,
                "message": "Request failed.",
                "errors": response.data,
            },
            status=response.status_code,
        )


    # REAL ERROR LOGGING


    traceback.print_exc()

    print("EXCEPTION TYPE:", exc.__class__.__name__)
    print("EXCEPTION:", str(exc))
    print("CONTEXT:", context)

    return Response(
        {
            "success": False,
            "message": "Something went wrong.",
            "errors": {
                "detail": str(exc),
                "type": exc.__class__.__name__,
            },
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


from accounts.models import User
from accounts.enums import RoleChoices



def get_team_user_ids(user):

    if user.role == RoleChoices.ADMIN:

        staff_ids = User.objects.filter(
            role=RoleChoices.STAFF,
            staff_invitation__invited_by=user
        ).values_list("id", flat=True)

        return list(staff_ids) + [user.id]

    elif user.role == RoleChoices.STAFF:

        admin = getattr(user.staff_invitation, "invited_by", None)

        ids = [user.id]

        if admin:
            ids.append(admin.id)

        return ids

    return [user.id]