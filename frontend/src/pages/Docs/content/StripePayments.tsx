import { Callout } from "../../../components/Docs/Callout"
import { CodeBlock } from "../../../components/Docs/CodeBlock"
import { ExternalLink } from "../../../components/Docs/ExternalLink"
import { InlineCode } from "../../../components/Docs/InlineCode"
import { List } from "../../../components/Docs/List"
import { Section } from "../../../components/Docs/Section"
import { Table } from "../../../components/Docs/Table"

const WEBHOOK_EVENTS = [
    "customer.subscription.created",
    "customer.subscription.updated",
    "customer.subscription.deleted",
]

const STRIPE_LISTEN = `stripe login
stripe listen \\
  --events ${WEBHOOK_EVENTS.join(",")} \\
  --forward-to localhost:8000/api/v1/billing/webhook`

const BACKEND_GATE = `from app.auth.current_user import require_active_subscription

@router.get("/reports")
async def get_reports(current_user: User = Depends(require_active_subscription)):
    ...`

export const StripePayments: React.FC = () => (
    <>
        <Section>
            <p>
                The app sells a single monthly subscription through Stripe. Stripe hosts the payment page (Checkout), so
                no card details ever touch your servers. Subscribers cancel or resume from the app's Membership page, and
                Stripe tells the backend about every other change, like renewals and failed payments, through a webhook.
            </p>
            <p>This guide is itself locked to subscribers, as an example of gating a feature.</p>
        </Section>

        <Section title="1. Create a Stripe account">
            <List ordered>
                <li>
                    Sign up at <ExternalLink href="https://stripe.com">stripe.com</ExternalLink>. If you already have an
                    account for another product, create a separate one for this app from the account switcher in the top
                    left, so payouts, branding and keys stay apart.
                </li>
                <li>Stay in <strong>test mode</strong> for everything below until you go live.</li>
            </List>
        </Section>

        <Section title="2. Create the product and price">
            <List ordered>
                <li>Go to <strong>Product catalog → Add product</strong>.</li>
                <li>Give it a name, and a <strong>recurring</strong> price of <strong>£9.99 GBP</strong> per month.</li>
                <li>Copy the price's ID. It starts with <InlineCode>price_</InlineCode>.</li>
            </List>
            <p>
                To change the price later, add a new price to the product and update <InlineCode>STRIPE_PRICE_ID</InlineCode>.
                The amounts shown in the app are <InlineCode>SUBSCRIPTION_AMOUNT</InlineCode> and{" "}
                <InlineCode>SUBSCRIPTION_FULL_AMOUNT</InlineCode> in{" "}
                <InlineCode>frontend/src/utils/billing.ts</InlineCode>, so update that too.
            </p>
        </Section>

        <Section title="3. Turn on Stripe's emails">
            <p>The app doesn't send billing emails itself, so let Stripe do it:</p>
            <List>
                <li>
                    In the <strong>Billing</strong> settings, turn on retries and emails for failed payments, including the
                    link to Stripe's hosted invoice page. That email is how a subscriber whose payment failed pays with a
                    new card. They lose access in the app until they do.
                </li>
                <li>
                    In the same settings, set what happens after all retries fail to <strong>cancel the
                    subscription</strong>. Once it's cancelled, they can subscribe again from the app.
                </li>
                <li>In the <strong>Customer emails</strong> settings, turn on receipts for successful payments.</li>
            </List>
        </Section>

        <Section title="4. Run it locally">
            <p>Add these to <InlineCode>backend/.env</InlineCode>:</p>
            <Table
                headings={["Name", "Value"]}
                rows={[
                    [<InlineCode>STRIPE_SECRET_KEY</InlineCode>, <>The test secret key, <InlineCode>sk_test_...</InlineCode>, from <strong>Developers → API keys</strong></>],
                    [<InlineCode>STRIPE_PRICE_ID</InlineCode>, "The price ID from step 2"],
                    [<InlineCode>STRIPE_WEBHOOK_SECRET</InlineCode>, "Printed by stripe listen, below"],
                ]}
            />
            <p>
                Stripe can't reach your machine, so the <ExternalLink href="https://docs.stripe.com/stripe-cli">Stripe
                CLI</ExternalLink> forwards webhooks to it. Log in, picking this app's account, then leave this running:
            </p>
            <CodeBlock code={STRIPE_LISTEN} />
            <p>
                It prints a <InlineCode>whsec_...</InlineCode> signing secret. That's your{" "}
                <InlineCode>STRIPE_WEBHOOK_SECRET</InlineCode>, and it stays the same between runs. Rebuild the backend so
                it picks up the new settings:
            </p>
            <CodeBlock code="docker compose -f compose/docker-compose.yml up -d --build backend worker" />
            <p>
                Subscribe from the <strong>Membership</strong> page with the test card <InlineCode>4242 4242 4242 4242</InlineCode>,
                any future expiry date and any CVC. The <InlineCode>stripe listen</InlineCode> terminal should show each
                webhook returning <InlineCode>200</InlineCode>.
            </p>
        </Section>

        <Section title="5. Go live">
            <List ordered>
                <li>Switch Stripe to live mode and create the product and price again. Test mode items don't carry over.</li>
                <li>Turn on Stripe's emails again in live mode.</li>
                <li>
                    Under <strong>Developers → Webhooks</strong>, add an endpoint for{" "}
                    <InlineCode>https://yourdomain.com/api/v1/billing/webhook</InlineCode> with these events:{" "}
                    {WEBHOOK_EVENTS.map((event, idx) => (
                        <span key={event}><InlineCode>{event}</InlineCode>{idx < WEBHOOK_EVENTS.length - 1 ? ", " : "."}</span>
                    ))}
                </li>
                <li>Add the live values to your production settings, then write them to the server and redeploy:</li>
            </List>
            <CodeBlock
                label="infrastructure/ansible/group_vars/vm01.yml"
                code={"stripe_secret_key: sk_live_...\nstripe_webhook_secret: whsec_...\nstripe_price_id: price_..."}
            />
            <CodeBlock code={"ansible-playbook -i hosts.ini playbooks/environment_variables.yml\nansible-playbook -i hosts.ini playbooks/deploy.yml"} />
            <Callout>
                The webhook secret is the live endpoint's, not the one <InlineCode>stripe listen</InlineCode> prints. A
                wrong secret makes every webhook fail with a <InlineCode>400</InlineCode>, so subscriptions never show up
                in the app.
            </Callout>
        </Section>

        <Section title="6. Lock your own features">
            <p>
                In the frontend, <InlineCode>user.is_subscribed</InlineCode> says whether the user has an active
                subscription. A docs step is locked by adding <InlineCode>requiresSubscription: true</InlineCode> to it in{" "}
                <InlineCode>frontend/src/pages/Docs/steps.ts</InlineCode>.
            </p>
            <p>
                That only hides things in the browser. Anything that must stay private needs locking on the backend, with
                the <InlineCode>require_active_subscription</InlineCode> dependency. It returns a{" "}
                <InlineCode>403</InlineCode> to anyone without an active subscription:
            </p>
            <CodeBlock label="backend/app/router/v1/your_router.py" code={BACKEND_GATE} />
        </Section>

        <Section title="Good to know">
            <List>
                <li>
                    Stripe is the source of truth. The backend never trusts the redirect back from Checkout. A new
                    subscription is stored when its webhook arrives, using the latest state fetched from Stripe.
                </li>
                <li>
                    Cancelling from the Membership page keeps access until the end of the paid period. Stripe then ends the
                    subscription and the webhook removes access.
                </li>
                <li>
                    Deleting an account deletes the Stripe customer too, which cancels their subscription straight away,
                    without a refund for the rest of the period.
                </li>
                <li>
                    Stripe is behind the <InlineCode>PaymentClient</InlineCode> interface in{" "}
                    <InlineCode>backend/app/external_services/payment</InlineCode>. To use another provider, write a new
                    implementation and return it from <InlineCode>get_payment_client</InlineCode>.
                </li>
            </List>
        </Section>
    </>
)
