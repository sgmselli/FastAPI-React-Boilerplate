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
    cancel_at_period_end: bool
    current_period_end: datetime | None
    started_at: datetime

class PaymentClient(ABC):

    @abstractmethod
    async def create_customer(self, email: str, user_id: int) -> str:
        pass

    @abstractmethod
    async def create_checkout_session(self, customer_id: str, user_id: int, success_url: str, cancel_url: str) -> str:
        pass

    @abstractmethod
    async def create_portal_session(self, customer_id: str, return_url: str) -> str:
        pass

    @abstractmethod
    async def retrieve_subscription(self, subscription_id: str) -> PaymentSubscription:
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
