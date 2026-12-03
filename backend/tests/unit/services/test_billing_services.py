import pytest

from app.exceptions.billing import AlreadySubscribed, NoBillingAccount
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
            "cancel_url": "http://localhost:3000/settings",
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


class TestCreatePortalSession:
    async def test_returns_the_portal_url(self):
        payment_client = make_mock_payment_client()

        url = await BillingService(make_mock_session(), payment_client).create_portal_session(make_user("cus_test"))

        assert url == "https://billing.payments.test/session"
        payment_client.create_portal_session.assert_awaited_once_with("cus_test", return_url="http://localhost:3000/settings")

    async def test_requires_a_customer(self):
        with pytest.raises(NoBillingAccount):
            await BillingService(make_mock_session(), make_mock_payment_client()).create_portal_session(make_user())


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
