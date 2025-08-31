from .models import (
    User, Booking, Listing, Payment
)
from .serializers import (
    UserSerializer, BookingSerializer, ListingSerializer, PaymentSerializer
)

from rest_framework.viewsets import ModelViewSet
from rest_framework import permissions
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.decorators import api_view


import requests
from dotenv import load_dotenv
import os

load_dotenv()

from rest_framework import viewsets, status
from rest_framework.response import Response
from .models import Booking
from .serializers import BookingSerializer
from .tasks import send_booking_confirmation_email

@api_view(['POST'])
def initiate_payment(request: Request):
    url = "https://api.chapa.co/v1/transaction/initialize"
    CHAPA_SECRET_KEY = os.getenv("CHAPA_PUBLIC_KEY")
    CHAPA_PHONE = os.getenv("TEST_PHONE")

    user = request.user
    data = request.data

    payload = {
        "amount": data['amount'],  # type:ignore
        "currency": "ETB",
        "email": "abebech_bekele@gmail.com",
        "first_name": user.firstname,
        "last_name": user.lastname,
        "phone_number": CHAPA_PHONE,
        "tx_ref": os.getenv('TX_REF'),
        "callback_url": "https://webhook.site/077164d6-29cb-40df-ba29-8a00e59a7e60",
        "return_url": "https://www.google.com/",
    }

    headers = {
        'Authorization': CHAPA_SECRET_KEY,
        'Content-Type': 'application/json'
    }

    response = requests.post(url, json=payload, headers=headers)

    if response.status_code != 200:
        return Response('Payment Failed! Please try again', status=403)

    chapa_data = response.json()

    payment = Payment(
        payment_id=chapa_data['transaction_id'],
        booking_id=data['booking_id'],  # type:ignore
        amount=data['amount']  # type:ignore
    )
    payment.save()

    return Response({
        'transaction_id': chapa_data['transaction_id'],
        'payment_status': chapa_data['status']
    })


@api_view(['POST'])
def verify_payment(request: Request):
    data = request.data

    if data['status'] != 'success':  # type:ignore
        return Response('Sorry, could not verify your payment!')

    payment = Payment.objects.get(pk=data['transaction_id'])  # type:ignore
    payment.status = payment.PaymentStatusChoices.CONFIRMED

    serializer = PaymentSerializer(payment)

    return Response({
        'message': 'payment successful',
        'data': serializer.data
    }, status=201)


class UserModelViewSet(ModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer


class ListingModelViewSet(ModelViewSet):
    queryset = Listing.objects.all()
    serializer_class = ListingSerializer


class BookingModelViewSet(ModelViewSet):
    queryset = Booking.objects.all()
    serializer_class = BookingSerializer

    def create(self, request: Request, users_pk: str):
        data = request.data
        user = request.user

        payload = {
            'user': user,
            'booking_id': data['booking_id'],  # type:ignore
            'amount': data['amount']  # type:ignore
        }

        response = requests.post('http://localhost:8000/payment', json=payload)

        if response.status_code != 201:
            return Response({
                "message": "Could not process your payment. Please try again!"
            }, 202)

        booking = Booking.objects.get(pk=data['booking_id'])  # type:ignore
        booking.status = Booking.StatusChoices.CONFIRMED
        send_booking_confirmation_email.delay(booking.id)

        return Response("create new booking")
