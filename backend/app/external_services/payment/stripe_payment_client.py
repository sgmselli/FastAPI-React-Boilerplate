import logging
from collections.abc import Mapping
from datetime import datetime, timezone
from functools import cached_property

import stripe

from app.core.config import settings
from app.exceptions.payment import InvalidWebhook, PaymentClientException
from app.external_services.payment.payment_client import PaymentClient, PaymentSubscription

logger = logging.getLogger(__name__)

SUBSCRIPTION_EVENTS = {
    "customer.subscription.created",
    "customer.subscription.updated",
    "customer.subscription.deleted",
}

class StripePaymentClient(PaymentClient):

    @cached_property
    def client(self) -> stripe.StripeClient:
        return stripe.StripeClient(settings.stripe_secret_key, http_client=stripe.HTTPXClient())

    async def create_customer(self, email: str, user_id: int) -> str:
        logger.info("Creating Stripe customer for user ID %s", user_id)
        try:
            customer = await self.client.v1.customers.create_async(params={
                "email": email,
                "metadata": {"user_id": str(user_id)},
            })
            return customer.id
        except stripe.StripeError:
            logger.exception("Error creating Stripe customer for user ID %s", user_id)
            raise PaymentClientException()

    async def create_checkout_session(self, customer_id: str, user_id: int, success_url: str, cancel_url: str) -> str:
        logger.info("Creating checkout session for user ID %s", user_id)
        try:
            session = await self.client.v1.checkout.sessions.create_async(params={
                "mode": "subscription",
                "customer": customer_id,
                "client_reference_id": str(user_id),
                "line_items": [{"price": settings.stripe_price_id, "quantity": 1}],
                "subscription_data": {"metadata": {"user_id": str(user_id)}},
                "success_url": success_url,
                "cancel_url": cancel_url,
            })
            return session.url
        except stripe.StripeError:
            logger.exception("Error creating checkout session for user ID %s", user_id)
            raise PaymentClientException()

    async def create_portal_session(self, customer_id: str, return_url: str) -> str:
        try:
            session = await self.client.v1.billing_portal.sessions.create_async(params={
                "customer": customer_id,
                "return_url": return_url,
            })
            return session.url
        except stripe.StripeError:
            logger.exception("Error creating billing portal session for customer %s", customer_id)
            raise PaymentClientException()

    async def retrieve_subscription(self, subscription_id: str) -> PaymentSubscription:
        try:
            subscription = await self.client.v1.subscriptions.retrieve_async(subscription_id)
        except stripe.StripeError:
            logger.exception("Error retrieving subscription %s", subscription_id)
            raise PaymentClientException()

        # The billing period lives on the subscription items, not the subscription itself
        items = subscription["items"]["data"]
        period_end = items[0]["current_period_end"] if items else None

        return PaymentSubscription(
            id=subscription["id"],
            customer_id=subscription["customer"],
            status=subscription["status"],
            cancel_at_period_end=subscription["cancel_at_period_end"],
            current_period_end=datetime.fromtimestamp(period_end, tz=timezone.utc) if period_end else None,
            started_at=datetime.fromtimestamp(subscription["start_date"], tz=timezone.utc),
        )

    async def delete_customer(self, customer_id: str) -> None:
        # Stripe cancels all of the customer's subscriptions immediately
        logger.info("Deleting Stripe customer %s", customer_id)
        try:
            await self.client.v1.customers.delete_async(customer_id)
        except stripe.InvalidRequestError as e:
            if e.code != "resource_missing":
                logger.exception("Error deleting Stripe customer %s", customer_id)
                raise PaymentClientException()
            logger.warning("Stripe customer %s was already deleted", customer_id)
        except stripe.StripeError:
            logger.exception("Error deleting Stripe customer %s", customer_id)
            raise PaymentClientException()

    def parse_webhook(self, payload: bytes, headers: Mapping[str, str]) -> str | None:
        try:
            event = stripe.Webhook.construct_event(payload, headers.get("stripe-signature"), settings.stripe_webhook_secret)
        except (ValueError, stripe.SignatureVerificationError):
            raise InvalidWebhook()

        obj = event["data"]["object"]

        if event["type"] == "checkout.session.completed":
            return obj["subscription"] if obj["mode"] == "subscription" else None
        if event["type"] in SUBSCRIPTION_EVENTS:
            return obj["id"]
        return None
