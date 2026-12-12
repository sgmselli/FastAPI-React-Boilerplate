import logging
from collections.abc import Mapping
from datetime import datetime, timezone
from functools import cached_property

import stripe

from app.core.config import settings
from app.exceptions.payment import InvalidWebhook, PaymentClientException
from app.external_services.payment.payment_client import PaymentClient, PaymentSubscription

logger = logging.getLogger(__name__)

ENDED_STATUSES = {"canceled", "incomplete_expired"}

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
            # A retry for the same user returns the same customer, rather than an orphaned duplicate
            customer = await self.client.v1.customers.create_async(
                params={"email": email, "metadata": {"user_id": str(user_id)}},
                options={"idempotency_key": f"customer-for-user-{user_id}"},
            )
            return customer.id
        except stripe.StripeError:
            logger.exception("Error creating Stripe customer for user ID %s", user_id)
            raise PaymentClientException()

    async def has_live_subscription(self, customer_id: str) -> bool:
        try:
            subscriptions = await self.client.v1.subscriptions.list_async(
                params={"customer": customer_id, "status": "all", "limit": 100}
            )
        except stripe.StripeError:
            logger.exception("Error listing subscriptions for customer %s", customer_id)
            raise PaymentClientException()

        return any(subscription["status"] not in ENDED_STATUSES for subscription in subscriptions.data)

    async def expire_open_checkout_sessions(self, customer_id: str) -> None:
        try:
            sessions = await self.client.v1.checkout.sessions.list_async(
                params={"customer": customer_id, "status": "open", "limit": 100}
            )
        except stripe.StripeError:
            logger.exception("Error listing checkout sessions for customer %s", customer_id)
            raise PaymentClientException()

        for session in sessions.data:
            try:
                await self.client.v1.checkout.sessions.expire_async(session["id"])
            except stripe.InvalidRequestError:
                # Completed or expired since it was listed
                logger.info("Checkout session %s could not be expired", session["id"])
            except stripe.StripeError:
                logger.exception("Error expiring checkout session %s", session["id"])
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

    async def retrieve_subscription(self, subscription_id: str) -> PaymentSubscription:
        try:
            subscription = await self.client.v1.subscriptions.retrieve_async(subscription_id)
        except stripe.StripeError:
            logger.exception("Error retrieving subscription %s", subscription_id)
            raise PaymentClientException()

        return self._to_payment_subscription(subscription)

    async def cancel_at_period_end(self, subscription_id: str) -> PaymentSubscription:
        logger.info("Scheduling cancellation of subscription %s", subscription_id)
        try:
            subscription = await self.client.v1.subscriptions.update_async(
                subscription_id, params={"cancel_at_period_end": True}
            )
        except stripe.StripeError:
            logger.exception("Error cancelling subscription %s", subscription_id)
            raise PaymentClientException()

        return self._to_payment_subscription(subscription)

    async def resume_subscription(self, subscription_id: str) -> PaymentSubscription:
        logger.info("Resuming subscription %s", subscription_id)
        try:
            current = await self.client.v1.subscriptions.retrieve_async(subscription_id)
            # A cancellation scheduled from the Stripe dashboard sets cancel_at rather than cancel_at_period_end
            params = {"cancel_at_period_end": False} if current["cancel_at_period_end"] else {"cancel_at": ""}
            subscription = await self.client.v1.subscriptions.update_async(subscription_id, params=params)
        except stripe.StripeError:
            logger.exception("Error resuming subscription %s", subscription_id)
            raise PaymentClientException()

        return self._to_payment_subscription(subscription)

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

        return event["data"]["object"]["id"] if event["type"] in SUBSCRIPTION_EVENTS else None

    def _to_payment_subscription(self, subscription: stripe.Subscription) -> PaymentSubscription:
        # The billing period lives on the subscription items, not the subscription itself
        items = subscription["items"]["data"]
        period_end = items[0]["current_period_end"] if items else None

        # cancel_at_period_end from our API, or cancel_at if scheduled from the Stripe dashboard
        cancels_at = subscription["cancel_at"] or (period_end if subscription["cancel_at_period_end"] else None)

        return PaymentSubscription(
            id=subscription["id"],
            customer_id=subscription["customer"],
            status=subscription["status"],
            cancels_at=datetime.fromtimestamp(cancels_at, tz=timezone.utc) if cancels_at else None,
            current_period_end=datetime.fromtimestamp(period_end, tz=timezone.utc) if period_end else None,
            started_at=datetime.fromtimestamp(subscription["start_date"], tz=timezone.utc),
        )
