from datetime import datetime, timezone

import pytest

from app.exceptions.billing import AlreadySubscribed, NoActiveSubscription
from app.exceptions.payment import InvalidWebhook
from app.models.subscription import Subscription
from app.models.user import User
from app.services.billing_services import BillingService
from tests.unit.mocks import make_mock_session, make_mock_payment_client, make_payment_subscription


def make_user(payment_customer_id: str | None = None, subscription: Subscription | None = None) -> User:
    return User(id=1, email="user@example.com", payment_customer_id=payment_customer_id, subscription=subscription)


def make_session_for(user: User):
    # The locked lookup re-reads the customer id from the database
    session = make_mock_session()
    session.execute.return_value.scalar_one.return_value = user.payment_customer_id
    return session


class TestCreateCheckoutSession:
    async def test_creates_and_stores_a_customer_on_first_checkout(self):
        user = make_user()
        session, payment_client = make_session_for(user), make_mock_payment_client()

        url = await BillingService(session, payment_client).create_checkout_session(user)

        assert url == "https://checkout.payments.test/session"
        payment_client.create_customer.assert_awaited_once_with("user@example.com", 1)
        assert user.payment_customer_id == "cus_test"
        session.flush.assert_awaited_once()

    async def test_rejects_a_subscription_paid_in_another_tab(self):
        # Stripe has the subscription, but its webhook hasn't synced it here yet
        user = make_user("cus_test")
        payment_client = make_mock_payment_client()
        payment_client.has_live_subscription.return_value = True

        with pytest.raises(AlreadySubscribed):
            await BillingService(make_session_for(user), payment_client).create_checkout_session(user)

        payment_client.has_live_subscription.assert_awaited_once_with("cus_test")
        payment_client.create_checkout_session.assert_not_awaited()

    async def test_expires_other_open_checkouts_before_creating_one(self):
        user = make_user("cus_test")
        payment_client = make_mock_payment_client()
        calls = []
        payment_client.expire_open_checkout_sessions.side_effect = lambda *_: calls.append("expire")
        payment_client.create_checkout_session.side_effect = lambda *_, **__: calls.append("create") or "https://checkout"

        await BillingService(make_session_for(user), payment_client).create_checkout_session(user)

        payment_client.expire_open_checkout_sessions.assert_awaited_once_with("cus_test")
        assert calls == ["expire", "create"]

    async def test_reuses_an_existing_customer(self):
        user = make_user(payment_customer_id="cus_existing")
        payment_client = make_mock_payment_client()

        await BillingService(make_session_for(user), payment_client).create_checkout_session(user)

        payment_client.create_customer.assert_not_awaited()
        assert payment_client.create_checkout_session.call_args.args[:2] == ("cus_existing", 1)

    async def test_returns_to_the_frontend(self):
        payment_client = make_mock_payment_client()

        user = make_user("cus_test")

        await BillingService(make_session_for(user), payment_client).create_checkout_session(user)

        assert payment_client.create_checkout_session.call_args.kwargs == {
            "success_url": "http://localhost:3000/billing/success",
            "cancel_url": "http://localhost:3000/membership",
        }

    @pytest.mark.parametrize("status", ["active", "trialing", "past_due"])
    async def test_rejects_a_user_with_a_live_subscription(self, status):
        user = make_user("cus_test", Subscription(payment_subscription_id="sub_test", status=status))
        payment_client = make_mock_payment_client()

        with pytest.raises(AlreadySubscribed):
            await BillingService(make_mock_session(), payment_client).create_checkout_session(user)

        payment_client.create_checkout_session.assert_not_awaited()

    async def test_allows_resubscribing_after_cancellation(self):
        user = make_user("cus_test", Subscription(payment_subscription_id="sub_old", status="canceled"))

        url = await BillingService(make_session_for(user), make_mock_payment_client()).create_checkout_session(user)

        assert url == "https://checkout.payments.test/session"


class TestCancelSubscription:
    async def test_schedules_the_cancellation_and_syncs_the_result(self, mocker):
        user = make_user("cus_test", Subscription(payment_subscription_id="sub_test", status="active"))
        payment_client = make_mock_payment_client()
        service = BillingService(make_mock_session(), payment_client)
        sync = mocker.patch.object(service, "sync_subscription")

        await service.cancel_subscription(user)

        payment_client.cancel_at_period_end.assert_awaited_once_with("sub_test")
        sync.assert_awaited_once_with(payment_client.cancel_at_period_end.return_value)

    @pytest.mark.parametrize("subscription", [
        None,
        Subscription(payment_subscription_id="sub_test", status="canceled"),
        Subscription(payment_subscription_id="sub_test", status="past_due"),
        Subscription(payment_subscription_id="sub_test", status="incomplete"),
    ])
    async def test_requires_an_active_subscription(self, subscription):
        payment_client = make_mock_payment_client()

        with pytest.raises(NoActiveSubscription):
            await BillingService(make_mock_session(), payment_client).cancel_subscription(make_user("cus_test", subscription))

        payment_client.cancel_at_period_end.assert_not_awaited()


class TestResumeSubscription:
    async def test_resumes_and_syncs_the_result(self, mocker):
        user = make_user("cus_test", Subscription(
            payment_subscription_id="sub_test",
            status="active",
            cancels_at=datetime(2030, 3, 17, tzinfo=timezone.utc),
        ))
        payment_client = make_mock_payment_client()
        service = BillingService(make_mock_session(), payment_client)
        sync = mocker.patch.object(service, "sync_subscription")

        await service.resume_subscription(user)

        payment_client.resume_subscription.assert_awaited_once_with("sub_test")
        sync.assert_awaited_once_with(payment_client.resume_subscription.return_value)

    async def test_does_nothing_when_no_cancellation_is_scheduled(self):
        subscription = Subscription(payment_subscription_id="sub_test", status="active")
        payment_client = make_mock_payment_client()

        result = await BillingService(make_mock_session(), payment_client).resume_subscription(make_user("cus_test", subscription))

        assert result is subscription
        payment_client.resume_subscription.assert_not_awaited()

    @pytest.mark.parametrize("subscription", [None, Subscription(payment_subscription_id="sub_test", status="past_due")])
    async def test_requires_an_active_subscription(self, subscription):
        payment_client = make_mock_payment_client()

        with pytest.raises(NoActiveSubscription):
            await BillingService(make_mock_session(), payment_client).resume_subscription(make_user("cus_test", subscription))

        payment_client.resume_subscription.assert_not_awaited()


class TestHandleWebhook:
    async def test_syncs_the_latest_state_of_the_subscription(self, mocker):
        payment_client = make_mock_payment_client()
        payment_client.parse_webhook.return_value = "sub_test"
        payment_client.retrieve_subscription.return_value = make_payment_subscription()
        service = BillingService(make_mock_session(), payment_client)
        sync = mocker.patch.object(service, "sync_subscription")

        await service.handle_webhook(b"{}", {"signature": "sig"})

        payment_client.parse_webhook.assert_called_once_with(b"{}", {"signature": "sig"})
        payment_client.retrieve_subscription.assert_awaited_once_with("sub_test")
        sync.assert_awaited_once_with(make_payment_subscription())

    async def test_ignores_webhooks_without_a_subscription(self):
        payment_client = make_mock_payment_client()

        await BillingService(make_mock_session(), payment_client).handle_webhook(b"{}", {})

        payment_client.retrieve_subscription.assert_not_awaited()

    async def test_invalid_webhooks_raise(self):
        payment_client = make_mock_payment_client()
        payment_client.parse_webhook.side_effect = InvalidWebhook()

        with pytest.raises(InvalidWebhook):
            await BillingService(make_mock_session(), payment_client).handle_webhook(b"{}", {})


class TestDeleteCustomer:
    async def test_deletes_the_customer(self):
        payment_client = make_mock_payment_client()

        await BillingService(make_mock_session(), payment_client).delete_customer(make_user("cus_test"))

        payment_client.delete_customer.assert_awaited_once_with("cus_test")

    async def test_does_nothing_without_a_customer(self):
        payment_client = make_mock_payment_client()

        await BillingService(make_mock_session(), payment_client).delete_customer(make_user())

        payment_client.delete_customer.assert_not_awaited()
