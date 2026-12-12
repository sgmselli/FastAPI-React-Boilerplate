from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

from app.db.base_class import Base
from app.external_services.payment.payment_client import PaymentSubscription


def make_mock_session(first_return: Base | None = None) -> MagicMock:
    """
    AsyncSession stand-in whose execute().scalars().first() resolves to
    `first_return`. Covers the single-row lookup shape used throughout
    the service layer (get_user_by_id/email/google_id and friends).

    session.add is a plain MagicMock (Session.add is sync even on
    AsyncSession); delete/flush/commit/refresh/execute are AsyncMocks.

    Services flush rather than commit - the request-scoped transaction is
    committed by get_session - but commit and refresh are still stubbed for
    any caller that owns its own transaction.
    """
    result = MagicMock()
    result.scalars.return_value.first.return_value = first_return

    session = MagicMock()
    session.execute = AsyncMock(return_value=result)
    session.add = MagicMock()
    session.delete = AsyncMock()
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session

def make_mock_s3_client() -> MagicMock:
    """
    S3Client stand-in. upload_fileobj, delete_object and delete_object_quietly
    are async on the real client, so they're AsyncMocks here; generate_presigned_url is sync and
    returns a URL built from the key so tests can assert which key it signed.
    """
    s3_client = MagicMock()
    s3_client.upload_fileobj = AsyncMock()
    s3_client.delete_object = AsyncMock()
    s3_client.delete_object_quietly = AsyncMock()
    s3_client.generate_presigned_url = MagicMock(side_effect=lambda key, **_: f"https://bucket.test/{key}?signed")
    return s3_client

def make_mock_payment_client() -> MagicMock:
    """
    PaymentClient stand-in. The create methods return fake ids and URLs so tests
    can assert what was passed through. Cancelling and resuming return the
    subscription as the provider would afterwards. parse_webhook is sync on the
    real client and returns None (an ignored webhook) unless a test sets it.
    """
    payment_client = MagicMock()
    payment_client.create_customer = AsyncMock(return_value="cus_test")
    payment_client.has_live_subscription = AsyncMock(return_value=False)
    payment_client.expire_open_checkout_sessions = AsyncMock()
    payment_client.create_checkout_session = AsyncMock(return_value="https://checkout.payments.test/session")
    payment_client.cancel_at_period_end = AsyncMock(
        return_value=make_payment_subscription(cancels_at=datetime(2030, 3, 17, tzinfo=timezone.utc))
    )
    payment_client.resume_subscription = AsyncMock(return_value=make_payment_subscription())
    payment_client.retrieve_subscription = AsyncMock()
    payment_client.delete_customer = AsyncMock()
    payment_client.parse_webhook = MagicMock(return_value=None)
    return payment_client

def make_payment_subscription(
    subscription_id: str = "sub_test",
    customer_id: str = "cus_test",
    status: str = "active",
    cancels_at: datetime | None = None,
    current_period_end: datetime | None = datetime(2030, 3, 17, tzinfo=timezone.utc),
    started_at: datetime = datetime(2030, 2, 17, tzinfo=timezone.utc),
) -> PaymentSubscription:
    return PaymentSubscription(
        id=subscription_id,
        customer_id=customer_id,
        status=status,
        cancels_at=cancels_at,
        current_period_end=current_period_end,
        started_at=started_at,
    )
