from datetime import datetime, timezone

from fastapi import HTTPException
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.current_user import require_active_subscription
from app.auth.jwt import create_access_token
from app.exceptions.payment import InvalidWebhook, PaymentClientException
from app.models.subscription import Subscription
from app.services.user_services import UserService
from tests.unit.mocks import make_payment_subscription


async def add_subscription(db_session: AsyncSession, user, status: str = "active", cancels_at: datetime | None = None) -> None:
    db_session.add(Subscription(
        user_id=user.id,
        payment_subscription_id="sub_test",
        status=status,
        cancels_at=cancels_at,
        started_at=datetime.now(timezone.utc),
    ))
    await db_session.commit()
    await db_session.refresh(user)


class TestCheckoutSession:
    async def test_requires_authentication(self, client: AsyncClient, payment_client):
        response = await client.post("/api/v1/billing/checkout-session")

        assert response.status_code == 401

    async def test_returns_the_checkout_url_and_stores_the_customer(
        self, client: AsyncClient, payment_client, make_user, db_session: AsyncSession
    ):
        user = await make_user(email="checkout@example.com")
        client.cookies.set("access_token", create_access_token({"sub": str(user.id)}))

        response = await client.post("/api/v1/billing/checkout-session")

        assert response.status_code == 200
        assert response.json() == {"url": "https://checkout.payments.test/session"}
        user_id = user.id
        db_session.expire_all()
        refreshed = await UserService(db_session).get_user_by_id(user_id)
        assert refreshed.payment_customer_id == "cus_test"

    async def test_rejects_an_existing_subscriber(
        self, client: AsyncClient, payment_client, make_user, db_session: AsyncSession
    ):
        user = await make_user(email="subscribed@example.com")
        await add_subscription(db_session, user)
        client.cookies.set("access_token", create_access_token({"sub": str(user.id)}))

        response = await client.post("/api/v1/billing/checkout-session")

        assert response.status_code == 409
        payment_client.create_checkout_session.assert_not_awaited()

    async def test_provider_failure_returns_502(self, client: AsyncClient, payment_client, make_user):
        user = await make_user(email="checkout-fail@example.com")
        client.cookies.set("access_token", create_access_token({"sub": str(user.id)}))
        payment_client.create_customer.side_effect = PaymentClientException()

        response = await client.post("/api/v1/billing/checkout-session")

        assert response.status_code == 502


async def subscribe(db_session: AsyncSession, user, status: str = "active", cancels_at: datetime | None = None) -> None:
    user.payment_customer_id = "cus_test"
    await add_subscription(db_session, user, status=status, cancels_at=cancels_at)


class TestCancel:
    async def test_schedules_the_cancellation_and_returns_the_user(
        self, client: AsyncClient, payment_client, make_user, db_session: AsyncSession
    ):
        user = await make_user(email="cancel@example.com")
        await subscribe(db_session, user)
        client.cookies.set("access_token", create_access_token({"sub": str(user.id)}))

        response = await client.post("/api/v1/billing/cancel")

        assert response.status_code == 200
        payment_client.cancel_at_period_end.assert_awaited_once_with("sub_test")
        body = response.json()
        assert body["is_subscribed"] is True
        assert body["subscription"]["cancels_at"] == "2030-03-17T00:00:00Z"

    async def test_requires_a_subscription(self, client: AsyncClient, payment_client, make_user):
        user = await make_user(email="cancel-none@example.com")
        client.cookies.set("access_token", create_access_token({"sub": str(user.id)}))

        response = await client.post("/api/v1/billing/cancel")

        assert response.status_code == 409
        payment_client.cancel_at_period_end.assert_not_awaited()

    async def test_rejects_a_subscription_that_is_not_active(
        self, client: AsyncClient, payment_client, make_user, db_session: AsyncSession
    ):
        user = await make_user(email="cancel-past-due@example.com")
        await subscribe(db_session, user, status="past_due")
        client.cookies.set("access_token", create_access_token({"sub": str(user.id)}))

        response = await client.post("/api/v1/billing/cancel")

        assert response.status_code == 409
        payment_client.cancel_at_period_end.assert_not_awaited()

    async def test_provider_failure_returns_502(
        self, client: AsyncClient, payment_client, make_user, db_session: AsyncSession
    ):
        user = await make_user(email="cancel-fail@example.com")
        await subscribe(db_session, user)
        client.cookies.set("access_token", create_access_token({"sub": str(user.id)}))
        payment_client.cancel_at_period_end.side_effect = PaymentClientException()

        response = await client.post("/api/v1/billing/cancel")

        assert response.status_code == 502


class TestResume:
    async def test_resumes_and_returns_the_user(
        self, client: AsyncClient, payment_client, make_user, db_session: AsyncSession
    ):
        user = await make_user(email="resume@example.com")
        await subscribe(db_session, user, cancels_at=datetime(2030, 3, 17, tzinfo=timezone.utc))
        client.cookies.set("access_token", create_access_token({"sub": str(user.id)}))

        response = await client.post("/api/v1/billing/resume")

        assert response.status_code == 200
        payment_client.resume_subscription.assert_awaited_once_with("sub_test")
        assert response.json()["subscription"]["cancels_at"] is None


class TestWebhook:
    async def test_passes_the_raw_body_and_headers_to_the_provider(self, client: AsyncClient, payment_client):
        await client.post("/api/v1/billing/webhook", content=b'{"raw": true}', headers={"X-Signature": "sig"})

        payload, headers = payment_client.parse_webhook.call_args.args
        assert payload == b'{"raw": true}'
        assert headers["x-signature"] == "sig"

    async def test_rejects_an_invalid_webhook(self, client: AsyncClient, payment_client):
        payment_client.parse_webhook.side_effect = InvalidWebhook()

        response = await client.post("/api/v1/billing/webhook", content=b"{}")

        assert response.status_code == 400
        payment_client.retrieve_subscription.assert_not_awaited()

    async def test_acknowledges_an_ignored_webhook(self, client: AsyncClient, payment_client):
        response = await client.post("/api/v1/billing/webhook", content=b"{}")

        assert response.status_code == 200
        payment_client.retrieve_subscription.assert_not_awaited()

    async def test_subscribes_the_user(
        self, client: AsyncClient, payment_client, make_user, db_session: AsyncSession
    ):
        user = await make_user(email="webhook@example.com")
        user.payment_customer_id = "cus_webhook"
        await db_session.commit()
        payment_client.parse_webhook.return_value = "sub_test"
        payment_client.retrieve_subscription.return_value = make_payment_subscription(customer_id="cus_webhook")

        response = await client.post("/api/v1/billing/webhook", content=b"{}")

        assert response.status_code == 200
        client.cookies.set("access_token", create_access_token({"sub": str(user.id)}))
        body = (await client.get("/api/v1/user/current")).json()
        assert body["is_subscribed"] is True
        assert body["subscription"]["status"] == "active"
        assert body["subscription"]["cancels_at"] is None
        assert body["subscription"]["started_at"] == "2030-02-17T00:00:00Z"
        assert body["subscription"]["has_ended"] is False

    async def test_cancellation_unsubscribes_the_user(
        self, client: AsyncClient, payment_client, make_user, db_session: AsyncSession
    ):
        user = await make_user(email="webhook-cancel@example.com")
        user.payment_customer_id = "cus_cancel"
        await add_subscription(db_session, user)
        payment_client.parse_webhook.return_value = "sub_test"
        payment_client.retrieve_subscription.return_value = make_payment_subscription(customer_id="cus_cancel", status="canceled")

        response = await client.post("/api/v1/billing/webhook", content=b"{}")

        assert response.status_code == 200
        user_id = user.id
        db_session.expire_all()
        refreshed = await UserService(db_session).get_user_by_id(user_id)
        assert refreshed.is_subscribed is False

    async def test_unknown_customer_is_acknowledged(self, client: AsyncClient, payment_client):
        payment_client.parse_webhook.return_value = "sub_test"
        payment_client.retrieve_subscription.return_value = make_payment_subscription(customer_id="cus_nobody")

        response = await client.post("/api/v1/billing/webhook", content=b"{}")

        assert response.status_code == 200

    async def test_provider_failure_returns_502_so_the_webhook_is_retried(self, client: AsyncClient, payment_client):
        payment_client.parse_webhook.return_value = "sub_test"
        payment_client.retrieve_subscription.side_effect = PaymentClientException()

        response = await client.post("/api/v1/billing/webhook", content=b"{}")

        assert response.status_code == 502


class TestDeleteAccountDeletesCustomer:
    async def test_deletes_the_payment_customer(
        self, client: AsyncClient, payment_client, make_user, db_session: AsyncSession
    ):
        user = await make_user(email="delete-sub@example.com")
        user.payment_customer_id = "cus_delete"
        await add_subscription(db_session, user)
        client.cookies.set("access_token", create_access_token({"sub": str(user.id)}))

        response = await client.delete("/api/v1/user/current")

        assert response.status_code == 204
        payment_client.delete_customer.assert_awaited_once_with("cus_delete")

    async def test_deletes_the_customer_before_any_subscription_is_synced(
        self, client: AsyncClient, payment_client, make_user, db_session: AsyncSession
    ):
        # Paid at checkout, but the webhook hasn't landed yet
        user = await make_user(email="delete-early@example.com")
        user.payment_customer_id = "cus_early"
        await db_session.commit()
        client.cookies.set("access_token", create_access_token({"sub": str(user.id)}))

        response = await client.delete("/api/v1/user/current")

        assert response.status_code == 204
        payment_client.delete_customer.assert_awaited_once_with("cus_early")

    async def test_keeps_the_account_when_deleting_the_customer_fails(
        self, client: AsyncClient, payment_client, make_user, db_session: AsyncSession
    ):
        user = await make_user(email="delete-sub-fail@example.com")
        user.payment_customer_id = "cus_fail"
        await db_session.commit()
        client.cookies.set("access_token", create_access_token({"sub": str(user.id)}))
        payment_client.delete_customer.side_effect = PaymentClientException()

        response = await client.delete("/api/v1/user/current")

        assert response.status_code == 502
        db_session.expire_all()
        assert await UserService(db_session).get_user_by_email("delete-sub-fail@example.com")


class TestRequireActiveSubscription:
    async def test_allows_a_subscriber(self, make_user, db_session: AsyncSession):
        user = await make_user(email="gate-ok@example.com")
        await add_subscription(db_session, user)

        assert await require_active_subscription(user) is user

    @pytest.mark.parametrize("status", [None, "past_due", "canceled"])
    async def test_rejects_everyone_else(self, make_user, db_session: AsyncSession, status):
        user = await make_user(email=f"gate-{status}@example.com")
        if status:
            await add_subscription(db_session, user, status=status)

        with pytest.raises(HTTPException) as exc:
            await require_active_subscription(user)

        assert exc.value.status_code == 403
