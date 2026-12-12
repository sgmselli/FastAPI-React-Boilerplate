from datetime import datetime, timezone

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.subscription import Subscription
from app.models.user import User
from app.services.billing_services import BillingService
from tests.unit.mocks import make_mock_payment_client, make_payment_subscription


async def make_customer(make_user, db_session: AsyncSession, email: str, customer_id: str = "cus_test") -> User:
    user = await make_user(email=email)
    user.payment_customer_id = customer_id
    await db_session.commit()
    return user


JANUARY = datetime(2030, 1, 1, tzinfo=timezone.utc)
JUNE = datetime(2030, 6, 1, tzinfo=timezone.utc)


def make_service(db_session: AsyncSession) -> BillingService:
    return BillingService(db_session, make_mock_payment_client())


class TestSyncSubscription:
    async def test_creates_a_subscription_for_the_customer(self, make_user, db_session: AsyncSession):
        user = await make_customer(make_user, db_session, "sync-create@example.com")

        subscription = await make_service(db_session).sync_subscription(make_payment_subscription(cancels_at=datetime(2030, 3, 17, tzinfo=timezone.utc)))

        assert subscription.user_id == user.id
        assert subscription.payment_subscription_id == "sub_test"
        assert subscription.status == "active"
        assert subscription.cancels_at == datetime(2030, 3, 17, tzinfo=timezone.utc)
        assert subscription.current_period_end == datetime(2030, 3, 17, tzinfo=timezone.utc)
        assert subscription.started_at == datetime(2030, 2, 17, tzinfo=timezone.utc)

    async def test_updates_an_existing_subscription(self, make_user, db_session: AsyncSession):
        await make_customer(make_user, db_session, "sync-update@example.com")
        service = make_service(db_session)
        first = await service.sync_subscription(make_payment_subscription())

        second = await service.sync_subscription(make_payment_subscription(status="canceled"))

        assert second.id == first.id
        assert second.status == "canceled"

    async def test_sees_a_subscription_committed_by_another_webhook(self, make_user, db_session: AsyncSession):
        # The user is loaded without a subscription, then another webhook commits
        # one behind the session's back - syncing must update it, not insert again
        user = await make_customer(make_user, db_session, "sync-race@example.com")
        assert user.subscription is None
        await db_session.execute(insert(Subscription).values(
            user_id=user.id,
            payment_subscription_id="sub_test",
            status="incomplete",
            started_at=datetime.now(timezone.utc),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        ))

        subscription = await make_service(db_session).sync_subscription(make_payment_subscription())

        assert subscription.status == "active"
        result = await db_session.execute(select(Subscription).where(Subscription.user_id == user.id))
        assert len(result.scalars().all()) == 1

    async def test_ignores_an_older_subscription(self, make_user, db_session: AsyncSession):
        await make_customer(make_user, db_session, "sync-stale@example.com")
        service = make_service(db_session)
        await service.sync_subscription(make_payment_subscription(subscription_id="sub_new", started_at=JUNE))

        current = await service.sync_subscription(make_payment_subscription(subscription_id="sub_old", status="past_due", started_at=JANUARY))

        assert (current.payment_subscription_id, current.status) == ("sub_new", "active")

    async def test_replaces_with_a_newer_subscription(self, make_user, db_session: AsyncSession):
        await make_customer(make_user, db_session, "sync-replace@example.com")
        service = make_service(db_session)
        await service.sync_subscription(make_payment_subscription(subscription_id="sub_old", status="canceled", started_at=JANUARY))

        current = await service.sync_subscription(make_payment_subscription(subscription_id="sub_new", started_at=JUNE))

        assert (current.payment_subscription_id, current.status, current.started_at) == ("sub_new", "active", JUNE)

    async def test_the_tracked_subscription_always_updates(self, make_user, db_session: AsyncSession):
        await make_customer(make_user, db_session, "sync-same@example.com")
        service = make_service(db_session)
        await service.sync_subscription(make_payment_subscription(started_at=JUNE))

        current = await service.sync_subscription(make_payment_subscription(status="canceled", started_at=JUNE))

        assert current.status == "canceled"

    async def test_ignores_an_unknown_customer(self, db_session: AsyncSession):
        assert await make_service(db_session).sync_subscription(make_payment_subscription(customer_id="cus_nobody")) is None


class TestGetOrCreateCustomer:
    async def test_uses_a_customer_committed_by_another_request(self, make_user, db_session: AsyncSession):
        # The loaded user is stale - another checkout already stored a customer
        user = await make_user(email="checkout-race@example.com")
        await db_session.execute(
            User.__table__.update().where(User.id == user.id).values(payment_customer_id="cus_other")
        )
        payment_client = make_mock_payment_client()

        await BillingService(db_session, payment_client).create_checkout_session(user)

        payment_client.create_customer.assert_not_awaited()
        assert payment_client.create_checkout_session.call_args.args[0] == "cus_other"
