import logging
from collections.abc import Mapping
from functools import lru_cache

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_session
from app.exceptions.billing import AlreadySubscribed, NoActiveSubscription
from app.external_services.payment.payment_client import PaymentClient, PaymentSubscription
from app.external_services.payment.stripe_payment_client import StripePaymentClient
from app.models.subscription import Subscription
from app.models.user import User

logger = logging.getLogger(__name__)

class BillingService:

    def __init__(self, session: AsyncSession, payment_client: PaymentClient):
        self.session = session
        self.payment_client = payment_client

    async def create_checkout_session(self, user: User) -> str:
        if user.subscription is not None and not user.subscription.has_ended:
            raise AlreadySubscribed()

        # The user stays locked from here, so checkouts from two tabs run one after the other
        customer_id = await self._get_or_create_customer(user)

        # Paid in another tab, but its webhook hasn't arrived yet
        if await self.payment_client.has_live_subscription(customer_id):
            raise AlreadySubscribed()
        # Only the newest checkout can be paid, so two tabs can't create two subscriptions
        await self.payment_client.expire_open_checkout_sessions(customer_id)

        return await self.payment_client.create_checkout_session(
            customer_id,
            user.id,
            success_url=f"{settings.frontend_url}/billing/success",
            cancel_url=f"{settings.frontend_url}/membership",
        )

    async def cancel_subscription(self, user: User) -> Subscription:
        subscription = self._active_subscription(user)
        payment_subscription = await self.payment_client.cancel_at_period_end(subscription.payment_subscription_id)
        # Synced from the response rather than the webhook, so the page updates straight away
        return await self.sync_subscription(payment_subscription)

    async def resume_subscription(self, user: User) -> Subscription:
        subscription = self._active_subscription(user)
        if subscription.cancels_at is None:
            return subscription
        payment_subscription = await self.payment_client.resume_subscription(subscription.payment_subscription_id)
        return await self.sync_subscription(payment_subscription)

    async def handle_webhook(self, payload: bytes, headers: Mapping[str, str]) -> None:
        subscription_id = self.payment_client.parse_webhook(payload, headers)
        if subscription_id is None:
            return

        # Webhooks can arrive out of order, so sync from the provider's current state
        payment_subscription = await self.payment_client.retrieve_subscription(subscription_id)
        await self.sync_subscription(payment_subscription)

    async def sync_subscription(self, payment_subscription: PaymentSubscription) -> Subscription | None:
        # The provider sends several webhooks for a new subscription at once, so lock
        # the user to handle them one at a time - otherwise each would insert a row
        result = await self.session.execute(
            select(User.id).where(User.payment_customer_id == payment_subscription.customer_id).with_for_update()
        )
        user_id = result.scalar_one_or_none()
        if user_id is None:
            logger.warning("No user for customer %s, ignoring subscription %s", payment_subscription.customer_id, payment_subscription.id)
            return None

        # Reloaded after the lock, to see a subscription another webhook just committed
        result = await self.session.execute(
            select(User).where(User.id == user_id).execution_options(populate_existing=True)
        )
        user = result.scalars().one()

        subscription = user.subscription

        if subscription is None:
            subscription = Subscription(user_id=user.id)
            user.subscription = subscription
        elif not self._should_update_subscription(subscription, payment_subscription):
            logger.info("Ignoring subscription %s, user ID %s has a newer one", payment_subscription.id, user.id)
            return subscription

        subscription.payment_subscription_id = payment_subscription.id
        subscription.status = payment_subscription.status
        subscription.cancels_at = payment_subscription.cancels_at
        subscription.current_period_end = payment_subscription.current_period_end
        subscription.started_at = payment_subscription.started_at

        self.session.add(subscription)
        await self.session.flush()

        logger.info("Synced subscription %s for user ID %s with status %s", payment_subscription.id, user.id, payment_subscription.status)
        return subscription

    async def delete_customer(self, user: User) -> None:
        if user.payment_customer_id is None:
            return

        await self.payment_client.delete_customer(user.payment_customer_id)

    def _should_update_subscription(self, current: Subscription, incoming: PaymentSubscription) -> bool:
        # One subscription is stored per user, so a different one only takes its place if it started later
        if current.payment_subscription_id == incoming.id:
            return True
        return incoming.started_at > current.started_at

    def _active_subscription(self, user: User) -> Subscription:
        if user.subscription is None or not user.subscription.is_active:
            raise NoActiveSubscription()
        return user.subscription

    async def _get_or_create_customer(self, user: User) -> str:
        # Locks the user, so concurrent checkouts can't each create a customer
        result = await self.session.execute(
            select(User.payment_customer_id).where(User.id == user.id).with_for_update()
        )
        customer_id = result.scalar_one()
        if customer_id is not None:
            return customer_id

        user.payment_customer_id = await self.payment_client.create_customer(user.email, user.id)
        self.session.add(user)
        await self.session.flush()

        return user.payment_customer_id

@lru_cache
def get_payment_client() -> PaymentClient:
    return StripePaymentClient()

def get_billing_service(
    session: AsyncSession = Depends(get_session),
    payment_client: PaymentClient = Depends(get_payment_client),
) -> BillingService:
    return BillingService(session, payment_client)
