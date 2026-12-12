import hashlib
import hmac
import json
import time
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
import stripe

from app.exceptions.payment import InvalidWebhook, PaymentClientException
from app.external_services.payment.payment_client import PaymentSubscription
from app.external_services.payment.stripe_payment_client import StripePaymentClient


def make_client() -> StripePaymentClient:
    # Replaces the lazily built Stripe SDK client, so no real request is ever made
    client = StripePaymentClient()
    client.client = MagicMock()
    return client


def signed_webhook(event_type: str, obj: dict, secret: str = "whsec_test") -> tuple[bytes, dict]:
    payload = json.dumps({"id": "evt_test", "object": "event", "type": event_type, "data": {"object": obj}}).encode()
    timestamp = int(time.time())
    signature = hmac.new(secret.encode(), f"{timestamp}.".encode() + payload, hashlib.sha256).hexdigest()
    return payload, {"stripe-signature": f"t={timestamp},v1={signature}"}


class TestCreateCustomer:
    async def test_tags_the_customer_with_the_user_id(self):
        client = make_client()
        client.client.v1.customers.create_async = AsyncMock(return_value=MagicMock(id="cus_test"))

        customer_id = await client.create_customer("user@example.com", 7)

        assert customer_id == "cus_test"
        client.client.v1.customers.create_async.assert_awaited_once_with(
            params={"email": "user@example.com", "metadata": {"user_id": "7"}},
            options={"idempotency_key": "customer-for-user-7"},
        )

    async def test_failure_raises_payment_client_exception(self):
        client = make_client()
        client.client.v1.customers.create_async = AsyncMock(side_effect=stripe.APIConnectionError("boom"))

        with pytest.raises(PaymentClientException):
            await client.create_customer("user@example.com", 7)


class TestHasLiveSubscription:
    def with_statuses(self, *statuses: str) -> StripePaymentClient:
        client = make_client()
        client.client.v1.subscriptions.list_async = AsyncMock(
            return_value=MagicMock(data=[{"status": status} for status in statuses])
        )
        return client

    @pytest.mark.parametrize("statuses", [("active",), ("canceled", "past_due"), ("incomplete",)])
    async def test_true_for_a_subscription_that_has_not_ended(self, statuses):
        assert await self.with_statuses(*statuses).has_live_subscription("cus_test") is True

    @pytest.mark.parametrize("statuses", [(), ("canceled", "incomplete_expired")])
    async def test_false_when_every_subscription_has_ended(self, statuses):
        assert await self.with_statuses(*statuses).has_live_subscription("cus_test") is False

    async def test_lists_every_status_for_the_customer(self):
        client = self.with_statuses()

        await client.has_live_subscription("cus_test")

        client.client.v1.subscriptions.list_async.assert_awaited_once_with(
            params={"customer": "cus_test", "status": "all", "limit": 100}
        )


class TestExpireOpenCheckoutSessions:
    async def test_expires_each_open_session(self):
        client = make_client()
        client.client.v1.checkout.sessions.list_async = AsyncMock(return_value=MagicMock(data=[{"id": "cs_1"}, {"id": "cs_2"}]))
        client.client.v1.checkout.sessions.expire_async = AsyncMock()

        await client.expire_open_checkout_sessions("cus_test")

        client.client.v1.checkout.sessions.list_async.assert_awaited_once_with(
            params={"customer": "cus_test", "status": "open", "limit": 100}
        )
        assert [c.args[0] for c in client.client.v1.checkout.sessions.expire_async.await_args_list] == ["cs_1", "cs_2"]

    async def test_skips_a_session_completed_since_it_was_listed(self):
        client = make_client()
        client.client.v1.checkout.sessions.list_async = AsyncMock(return_value=MagicMock(data=[{"id": "cs_1"}, {"id": "cs_2"}]))
        client.client.v1.checkout.sessions.expire_async = AsyncMock(
            side_effect=[stripe.InvalidRequestError("Already complete", param=None), None]
        )

        await client.expire_open_checkout_sessions("cus_test")

        assert client.client.v1.checkout.sessions.expire_async.await_count == 2

    async def test_failure_raises_payment_client_exception(self):
        client = make_client()
        client.client.v1.checkout.sessions.list_async = AsyncMock(side_effect=stripe.APIConnectionError("boom"))

        with pytest.raises(PaymentClientException):
            await client.expire_open_checkout_sessions("cus_test")


class TestCreateCheckoutSession:
    async def test_creates_a_subscription_checkout_for_the_configured_price(self):
        client = make_client()
        client.client.v1.checkout.sessions.create_async = AsyncMock(return_value=MagicMock(url="https://checkout.test"))

        url = await client.create_checkout_session("cus_test", 7, "https://app/success", "https://app/cancel")

        assert url == "https://checkout.test"
        params = client.client.v1.checkout.sessions.create_async.call_args.kwargs["params"]
        assert params["mode"] == "subscription"
        assert params["customer"] == "cus_test"
        assert params["line_items"] == [{"price": "price_test", "quantity": 1}]
        assert (params["success_url"], params["cancel_url"]) == ("https://app/success", "https://app/cancel")

    async def test_failure_raises_payment_client_exception(self):
        client = make_client()
        client.client.v1.checkout.sessions.create_async = AsyncMock(side_effect=stripe.APIError("boom"))

        with pytest.raises(PaymentClientException):
            await client.create_checkout_session("cus_test", 7, "https://app/success", "https://app/cancel")


def stripe_subscription(**overrides) -> stripe.Subscription:
    return stripe.Subscription.construct_from({
        "id": "sub_test",
        "customer": "cus_test",
        "status": "active",
        "cancel_at": None,
        "cancel_at_period_end": False,
        "start_date": 1_897_000_000,
        "items": {"object": "list", "data": [{"object": "subscription_item", "current_period_end": 1_900_000_000}]},
        **overrides,
    }, "sk_test_dummy")


class TestRetrieveSubscription:
    async def test_maps_the_stripe_subscription(self):
        client = make_client()
        client.client.v1.subscriptions.retrieve_async = AsyncMock(return_value=stripe_subscription())

        subscription = await client.retrieve_subscription("sub_test")

        assert subscription == PaymentSubscription(
            id="sub_test",
            customer_id="cus_test",
            status="active",
            cancels_at=None,
            current_period_end=datetime.fromtimestamp(1_900_000_000, tz=timezone.utc),
            started_at=datetime.fromtimestamp(1_897_000_000, tz=timezone.utc),
        )

    async def test_a_scheduled_cancellation_ends_at_cancel_at(self):
        # What the Stripe dashboard sets - cancel_at_period_end stays False
        client = make_client()
        client.client.v1.subscriptions.retrieve_async = AsyncMock(return_value=stripe_subscription(cancel_at=1_899_000_000))

        subscription = await client.retrieve_subscription("sub_test")

        assert subscription.cancels_at == datetime.fromtimestamp(1_899_000_000, tz=timezone.utc)

    async def test_cancel_at_period_end_ends_at_the_period_end(self):
        client = make_client()
        client.client.v1.subscriptions.retrieve_async = AsyncMock(return_value=stripe_subscription(cancel_at_period_end=True))

        subscription = await client.retrieve_subscription("sub_test")

        assert subscription.cancels_at == datetime.fromtimestamp(1_900_000_000, tz=timezone.utc)

    async def test_period_end_is_none_without_items(self):
        client = make_client()
        client.client.v1.subscriptions.retrieve_async = AsyncMock(
            return_value=stripe_subscription(status="incomplete", items={"object": "list", "data": []})
        )

        subscription = await client.retrieve_subscription("sub_test")

        assert subscription.current_period_end is None

    async def test_failure_raises_payment_client_exception(self):
        client = make_client()
        client.client.v1.subscriptions.retrieve_async = AsyncMock(side_effect=stripe.APIConnectionError("boom"))

        with pytest.raises(PaymentClientException):
            await client.retrieve_subscription("sub_test")


class TestCancelAtPeriodEnd:
    async def test_schedules_the_cancellation(self):
        client = make_client()
        client.client.v1.subscriptions.update_async = AsyncMock(return_value=stripe_subscription(cancel_at_period_end=True))

        subscription = await client.cancel_at_period_end("sub_test")

        client.client.v1.subscriptions.update_async.assert_awaited_once_with("sub_test", params={"cancel_at_period_end": True})
        assert subscription.cancels_at == datetime.fromtimestamp(1_900_000_000, tz=timezone.utc)

    async def test_failure_raises_payment_client_exception(self):
        client = make_client()
        client.client.v1.subscriptions.update_async = AsyncMock(side_effect=stripe.APIConnectionError("boom"))

        with pytest.raises(PaymentClientException):
            await client.cancel_at_period_end("sub_test")


class TestResumeSubscription:
    async def test_undoes_cancel_at_period_end(self):
        client = make_client()
        client.client.v1.subscriptions.retrieve_async = AsyncMock(return_value=stripe_subscription(cancel_at_period_end=True))
        client.client.v1.subscriptions.update_async = AsyncMock(return_value=stripe_subscription())

        subscription = await client.resume_subscription("sub_test")

        client.client.v1.subscriptions.update_async.assert_awaited_once_with("sub_test", params={"cancel_at_period_end": False})
        assert subscription.cancels_at is None

    async def test_clears_a_cancel_at_date(self):
        client = make_client()
        client.client.v1.subscriptions.retrieve_async = AsyncMock(return_value=stripe_subscription(cancel_at=1_899_000_000))
        client.client.v1.subscriptions.update_async = AsyncMock(return_value=stripe_subscription())

        await client.resume_subscription("sub_test")

        client.client.v1.subscriptions.update_async.assert_awaited_once_with("sub_test", params={"cancel_at": ""})


class TestDeleteCustomer:
    async def test_deletes_the_customer(self):
        client = make_client()
        client.client.v1.customers.delete_async = AsyncMock()

        await client.delete_customer("cus_test")

        client.client.v1.customers.delete_async.assert_awaited_once_with("cus_test")

    async def test_an_already_deleted_customer_is_not_an_error(self):
        client = make_client()
        client.client.v1.customers.delete_async = AsyncMock(
            side_effect=stripe.InvalidRequestError("No such customer", param="id", code="resource_missing")
        )

        await client.delete_customer("cus_test")

    async def test_other_invalid_requests_raise_payment_client_exception(self):
        client = make_client()
        client.client.v1.customers.delete_async = AsyncMock(
            side_effect=stripe.InvalidRequestError("Wrong mode", param=None, code="resource_invalid")
        )

        with pytest.raises(PaymentClientException):
            await client.delete_customer("cus_test")

    async def test_other_failures_raise_payment_client_exception(self):
        client = make_client()
        client.client.v1.customers.delete_async = AsyncMock(side_effect=stripe.APIConnectionError("boom"))

        with pytest.raises(PaymentClientException):
            await client.delete_customer("cus_test")


class TestParseWebhook:
    @pytest.mark.parametrize("event_type", [
        "customer.subscription.created",
        "customer.subscription.updated",
        "customer.subscription.deleted",
    ])
    def test_subscription_events_return_the_subscription_id(self, event_type):
        payload, headers = signed_webhook(event_type, {"id": "sub_test", "object": "subscription"})

        assert StripePaymentClient().parse_webhook(payload, headers) == "sub_test"

    def test_completed_checkout_is_ignored(self):
        # customer.subscription.created covers a new subscription
        payload, headers = signed_webhook("checkout.session.completed", {"mode": "subscription", "subscription": "sub_test"})

        assert StripePaymentClient().parse_webhook(payload, headers) is None

    def test_other_events_are_ignored(self):
        payload, headers = signed_webhook("invoice.paid", {"id": "in_test"})

        assert StripePaymentClient().parse_webhook(payload, headers) is None

    def test_wrong_signature_is_invalid(self):
        payload, headers = signed_webhook("customer.subscription.updated", {"id": "sub_test"}, secret="whsec_wrong")

        with pytest.raises(InvalidWebhook):
            StripePaymentClient().parse_webhook(payload, headers)

    def test_missing_signature_is_invalid(self):
        payload, _ = signed_webhook("customer.subscription.updated", {"id": "sub_test"})

        with pytest.raises(InvalidWebhook):
            StripePaymentClient().parse_webhook(payload, {})
