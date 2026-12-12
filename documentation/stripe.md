# Stripe Payments

The app sells a single monthly subscription (£9.99 by default) through Stripe. Payments are inert until you supply keys — `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` and `STRIPE_PRICE_ID` are blank in [`.example.env`](../backend/.example.env). Without them, checkout returns a 502 and every webhook is rejected.

The in-app guide (Docs → Stripe payments) covers the same setup, and is itself locked to subscribers as an example of gating a feature.

## How it works

1. **Subscribing.** The user clicks Subscribe. `POST /api/v1/billing/checkout-session` ([`billing.py`](../backend/app/router/v1/billing.py)) creates a Stripe customer the first time, and returns a Stripe Checkout URL. The browser goes to Stripe to pay, then comes back to `/billing/success`.
2. **Syncing.** Stripe sends a `customer.subscription.*` webhook to `POST /api/v1/billing/webhook`. The backend verifies the signature, fetches the subscription's current state from Stripe, and stores it in the `subscriptions` table. The redirect back from Checkout is never trusted. `/billing/success` polls `/user/current` until the webhook has landed.
3. **Access.** `user.is_subscribed` is true for an `active` or `trialing` subscription. The frontend uses it to lock UI, and the backend's `require_active_subscription` dependency ([`current_user.py`](../backend/app/auth/current_user.py)) returns a 403 to anyone without one.
4. **Cancelling.** From the Membership page. `POST /api/v1/billing/cancel` sets the subscription to end with its paid period, so the user keeps access until then. `POST /api/v1/billing/resume` undoes it. Both update the row from Stripe's response straight away.
5. **Failed payments.** A failed renewal makes the subscription `past_due`, which removes access. Stripe retries the payment and emails the user a link to pay. If every retry fails, Stripe cancels the subscription and the user can subscribe again.
6. **Deleting an account** deletes the Stripe customer, which cancels their subscriptions immediately, without a refund.

Stripe sits behind the `PaymentClient` interface in [`external_services/payment`](../backend/app/external_services/payment/payment_client.py). To use another provider, write a new implementation and return it from `get_payment_client` in [`billing_services.py`](../backend/app/services/billing_services.py).

## 1. Create a Stripe account

Sign up at [stripe.com](https://stripe.com). If you already have an account for another product, create a separate one for this app from the account switcher (top left), so payouts, branding and keys stay apart. Do everything below in **test mode** first.

## 2. Create the product and price

1. **Product catalog** → **Add product**.
2. Add a **recurring** price: **£9.99 GBP**, **monthly**.
3. Copy the price's ID (`price_...`). That's `STRIPE_PRICE_ID`.

To change the price later, add a new price and update `STRIPE_PRICE_ID`. The amounts shown in the app are display only — update `SUBSCRIPTION_AMOUNT` and `SUBSCRIPTION_FULL_AMOUNT` in [`frontend/src/utils/billing.ts`](../frontend/src/utils/billing.ts) to match.

## 3. Turn on Stripe's emails

The app sends no billing emails itself.

- **Billing settings** → failed payments: turn on retries and the email for failed card payments, **including the link to Stripe's hosted payment page**. That email is the only way a user with a failed payment can pay.
- In the same settings, set what happens **after all retries fail** to **cancel the subscription**. Otherwise it stays `past_due` and the user can't subscribe again.
- **Customer emails**: turn on receipts for successful payments.

In test mode, Stripe only emails your own team's addresses.

## 4. Run it locally

Add the test keys to `backend/.env`:

| Variable | Value |
|---|---|
| `STRIPE_SECRET_KEY` | Test secret key (`sk_test_...`), from **Developers → API keys** |
| `STRIPE_PRICE_ID` | The price ID from step 2 |
| `STRIPE_WEBHOOK_SECRET` | Printed by `stripe listen`, below |

Stripe can't reach your machine, so the [Stripe CLI](https://docs.stripe.com/stripe-cli) forwards webhooks to it. Log in, picking this app's account, then leave `stripe listen` running:

```bash
stripe login
stripe listen \
  --events customer.subscription.created,customer.subscription.updated,customer.subscription.deleted \
  --forward-to localhost:8000/api/v1/billing/webhook
```

It prints a `whsec_...` signing secret, which is your `STRIPE_WEBHOOK_SECRET`. It stays the same between runs. Rebuild so the backend picks up the new values:

```bash
docker compose -f compose/docker-compose.yml up -d --build backend worker
```

Subscribe from the Membership page with the test card `4242 4242 4242 4242`, any future expiry date and any CVC. Each webhook should show a `200` in the `stripe listen` terminal.

> **A wrong webhook secret fails silently from the user's side.** Every webhook gets a `400`, so payments go through but subscriptions never show up in the app. Check the `stripe listen` output first if a subscription doesn't appear.

## 5. Go live

1. Activate the account: business details, a bank account for payouts and the statement descriptor.
2. Switch to live mode and create the product and price again — test mode items don't carry over.
3. Check the settings from step 3 in live mode.
4. **Developers → Webhooks** → add an endpoint for `https://yourdomain.com/api/v1/billing/webhook` with `customer.subscription.created`, `customer.subscription.updated` and `customer.subscription.deleted`.
5. Add the live values to `infrastructure/ansible/group_vars/vm01.yml` — the webhook secret is the live endpoint's, not the one `stripe listen` prints:

   ```yaml
   stripe_secret_key: sk_live_...
   stripe_webhook_secret: whsec_...
   stripe_price_id: price_...
   ```

6. From `infrastructure/ansible`, write them to the server and redeploy:

   ```bash
   ansible-playbook -i hosts.ini playbooks/environment_variables.yml
   ansible-playbook -i hosts.ini playbooks/deploy.yml
   ```

## Locking your own features

- **Frontend:** check `user.is_subscribed`. A docs step is locked by adding `requiresSubscription: true` to it in [`steps.ts`](../frontend/src/pages/Docs/steps.ts). This only hides things in the browser — the content still ships in the bundle.
- **Backend:** anything that must stay private needs the `require_active_subscription` dependency:

  ```python
  from app.auth.current_user import require_active_subscription

  @router.get("/reports")
  async def get_reports(current_user: User = Depends(require_active_subscription)):
      ...
  ```

## Edge cases handled

- **Webhooks arriving together or out of order.** Each sync locks the user's row and fetches the subscription's current state from Stripe, so duplicate and late webhooks can't create two rows or apply stale data.
- **A webhook about an old subscription.** One row is stored per user. A different subscription only replaces it if it started later.
- **Two checkouts at once.** Starting a checkout locks the user, refuses if Stripe already has a live subscription (paid in another tab, webhook not yet arrived), and expires the customer's other open checkouts, so only the newest one can be paid.
- **Retried customer creation.** Customers are created with an idempotency key per user, so a retry after a failure returns the same customer instead of a duplicate.
