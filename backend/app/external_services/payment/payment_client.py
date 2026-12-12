from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

@dataclass(frozen=True)
class PaymentSubscription:
    # status is one of active, trialing, past_due, unpaid, incomplete, incomplete_expired, canceled or paused
    id: str
    customer_id: str
    status: str
    # When a scheduled cancellation takes effect, or None if it renews
    cancels_at: datetime | None
    current_period_end: datetime | None
    started_at: datetime

class PaymentClient(ABC):

    @abstractmethod
    async def create_customer(self, email: str, user_id: int) -> str:
        pass

    @abstractmethod
    async def has_live_subscription(self, customer_id: str) -> bool:
        """Whether the provider has a subscription for the customer that hasn't ended."""
        pass

    @abstractmethod
    async def expire_open_checkout_sessions(self, customer_id: str) -> None:
        """Stops any unfinished checkouts for the customer from being paid."""
        pass

    @abstractmethod
    async def create_checkout_session(self, customer_id: str, user_id: int, success_url: str, cancel_url: str) -> str:
        pass

    @abstractmethod
    async def retrieve_subscription(self, subscription_id: str) -> PaymentSubscription:
        pass

    @abstractmethod
    async def cancel_at_period_end(self, subscription_id: str) -> PaymentSubscription:
        """Schedules the subscription to end when its paid period does."""
        pass

    @abstractmethod
    async def resume_subscription(self, subscription_id: str) -> PaymentSubscription:
        """Removes a scheduled cancellation, so the subscription renews again."""
        pass

    @abstractmethod
    async def delete_customer(self, customer_id: str) -> None:
        """Deletes the customer and immediately cancels all of their subscriptions."""
        pass

    @abstractmethod
    def parse_webhook(self, payload: bytes, headers: Mapping[str, str]) -> str | None:
        """
        Verifies the webhook and returns the ID of the subscription it concerns,
        or None when it doesn't affect a subscription. Raises InvalidWebhook.
        """
        pass
