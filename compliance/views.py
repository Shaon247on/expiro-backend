from django.shortcuts import render
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.conf import settings
from .serializers import ContactUsSerializer
from rest_framework.permissions import AllowAny
from accounts.utils import _send_smtp_email





class ContactUsView(APIView):
    permission_classes = [AllowAny]  

    def post(self, request):
        serializer = ContactUsSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                {
                    "success": False,
                    "message": "Validation failed.",
                    "errors": serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            contact = serializer.save()

            #  Send email
            subject = "New Contact Us Message"
            message = f"""
            Name: {contact.name}
            Email: {contact.email}
            Message: {contact.message}
            """



            html_content = f"""
            <h3>New Contact Message</h3>
            <p><b>Name:</b> {contact.name}<
            <p><b>Email:</b> {contact.email}</p>
            <p><b>Message:</b><br>{contact.message}</p>
            """

            _send_smtp_email(
                to_email="mdabrahon926@gmail.com",
                subject=subject,
                html_content=html_content
            )

            return Response(
                {
                    "success": True,
                    "message": "Message sent successfully.",
                    "data": ContactUsSerializer(contact).data,
                },
                status=status.HTTP_201_CREATED,
            )

        except Exception as e:
            return Response(
                {
                    "success": False,
                    "message": "Something went wrong.",
                    "errors": {"detail": [str(e)]},
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )