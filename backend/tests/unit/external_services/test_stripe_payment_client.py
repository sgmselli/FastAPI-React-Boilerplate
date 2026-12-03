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
        client.client.v1.customers.create_async.assert_awaited_once_with(params={
            "email": "user@example.com",
            "metadata": {"user_id": "7"},
        })

    async def test_failure_raises_payment_client_exception(self):
        client = make_client()
        client.client.v1.customers.create_async = AsyncMock(side_effect=stripe.APIConnectionError("boom"))

        with pytest.raises(PaymentClientException):
            await client.create_customer("user@example.com", 7)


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


class TestRetrieveSubscription:
    async def test_maps_the_stripe_subscription(self):
        client = make_client()
        client.client.v1.subscriptions.retrieve_async = AsyncMock(return_value=stripe.Subscription.construct_from({
            "id": "sub_test",
            "customer": "cus_test",
            "status": "active",
            "cancel_at_period_end": True,
            "start_date": 1_897_000_000,
            "items": {"object": "list", "data": [{"object": "subscription_item", "current_period_end": 1_900_000_000}]},
        }, "sk_test_dummy"))

        subscription = await client.retrieve_subscription("sub_test")

        assert subscription == PaymentSubscription(
            id="sub_test",
            customer_id="cus_test",
            status="active",
            cancel_at_period_end=True,
            current_period_end=datetime.fromtimestamp(1_900_000_000, tz=timezone.utc),
            started_at=datetime.fromtimestamp(1_897_000_000, tz=timezone.utc),
        )

    async def test_period_end_is_none_without_items(self):
        client = make_client()
        client.client.v1.subscriptions.retrieve_async = AsyncMock(return_value=stripe.Subscription.construct_from({
            "id": "sub_test", "customer": "cus_test", "status": "incomplete",
            "cancel_at_period_end": False, "start_date": 1_897_000_000, "items": {"object": "list", "data": []},
        }, "sk_test_dummy"))

        subscription = await client.retrieve_subscription("sub_test")

        assert subscription.current_period_end is None

    async def test_failure_raises_payment_client_exception(self):
        client = make_client()
        client.client.v1.subscriptions.retrieve_async = AsyncMock(side_effect=stripe.APIConnectionError("boom"))

        with pytest.raises(PaymentClientException):
            await client.retrieve_subscription("sub_test")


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

    def test_completed_subscription_checkout_returns_its_subscription_id(self):
        payload, headers = signed_webhook("checkout.session.completed", {"mode": "subscription", "subscription": "sub_test"})

        assert StripePaymentClient().parse_webhook(payload, headers) == "sub_test"

    def test_completed_one_off_checkout_is_ignored(self):
        payload, headers = signed_webhook("checkout.session.completed", {"mode": "payment", "subscription": None})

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
