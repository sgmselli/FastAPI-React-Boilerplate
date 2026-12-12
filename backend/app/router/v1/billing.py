import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.auth.current_user import get_current_user_or_raise_http_error
from app.exceptions.billing import AlreadySubscribed, NoActiveSubscription
from app.exceptions.payment import InvalidWebhook, PaymentClientException
from app.models.user import User
from app.schema.billing import RedirectUrlResponse
from app.schema.user import UserResponse
from app.services.billing_services import BillingService, get_billing_service

logger = logging.getLogger(__name__)

router = APIRouter()

PAYMENT_PROVIDER_ERROR = "We couldn't reach our payment provider. Please try again."

@router.post("/checkout-session", response_model=RedirectUrlResponse)
async def create_checkout_session(
    current_user: User = Depends(get_current_user_or_raise_http_error),
    billing_service: BillingService = Depends(get_billing_service),
):
    try:
        url = await billing_service.create_checkout_session(current_user)
    except AlreadySubscribed as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except PaymentClientException:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=PAYMENT_PROVIDER_ERROR)

    return RedirectUrlResponse(url=url)

@router.post("/cancel", response_model=UserResponse)
async def cancel_subscription(
    current_user: User = Depends(get_current_user_or_raise_http_error),
    billing_service: BillingService = Depends(get_billing_service),
):
    try:
        await billing_service.cancel_subscription(current_user)
    except NoActiveSubscription as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except PaymentClientException:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=PAYMENT_PROVIDER_ERROR)

    return current_user

@router.post("/resume", response_model=UserResponse)
async def resume_subscription(
    current_user: User = Depends(get_current_user_or_raise_http_error),
    billing_service: BillingService = Depends(get_billing_service),
):
    try:
        await billing_service.resume_subscription(current_user)
    except NoActiveSubscription as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except PaymentClientException:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=PAYMENT_PROVIDER_ERROR)

    return current_user

@router.post("/webhook", status_code=status.HTTP_200_OK)
async def payment_webhook(
    request: Request,
    billing_service: BillingService = Depends(get_billing_service),
):
    try:
        await billing_service.handle_webhook(await request.body(), request.headers)
    except InvalidWebhook as e:
        logger.warning("Rejected payment webhook with an invalid payload or signature")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except PaymentClientException:
        # A non-2xx response makes the provider retry the webhook later
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=PAYMENT_PROVIDER_ERROR)
