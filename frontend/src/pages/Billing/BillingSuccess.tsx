/**
 * Where Stripe Checkout sends the user after they pay.
 *
 * Stripe redirects the browser here and sends its webhook to the backend at
 * the same time, so the subscription may not exist yet when this page loads.
 * Rather than read is_subscribed once, the page polls GET /user/current:
 *
 * - Already subscribed (the webhook won the race): shows success, no polling.
 * - Otherwise polls straight away, then every POLL_INTERVAL_MS. A failed
 *   request counts as "not yet", so a network blip doesn't end it.
 * - Once subscribed, setUser updates the whole app (sidebar lock, Settings),
 *   which flips `subscribed` and ends the effect.
 * - After MAX_POLLS (about 15 seconds) it stops and tells the user to refresh.
 *   Stripe keeps retrying a failed webhook in the background.
 *
 * Polls are chained with setTimeout rather than setInterval, so a slow
 * response can't overlap the next. The cleanup cancels a pending poll and
 * ignores any in-flight response when the user leaves, or when React's
 * StrictMode runs the effect twice in development.
 */
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { getCurrentUser } from "../../api/user";
import { Loading } from "../../components/Loading";
import { useAuth } from "../../contexts/auth";
import usePageTitle from "../../hooks/usePageTitle";
import { docsPath, docsSteps } from "../Docs/steps";

const POLL_INTERVAL_MS = 1500;
const MAX_POLLS = 10;

const subscriberStep = docsSteps.find((step) => step.requiresSubscription);

export const BillingSuccess: React.FC = () => {

    usePageTitle("Subscription");

    const { user, setUser } = useAuth();
    const subscribed = user?.is_subscribed ?? false;
    const [timedOut, setTimedOut] = useState<boolean>(false);

    useEffect(() => {
        if (subscribed) return;

        let cancelled = false;
        let timer: ReturnType<typeof setTimeout>;
        let polls = 0;

        const poll = async () => {
            polls++;
            try {
                const latest = await getCurrentUser();
                if (cancelled) return;
                if (latest.is_subscribed) {
                    setUser(latest);
                    return;
                }
            } catch {
                // Treated like "not yet" - the next poll tries again
            }
            if (cancelled) return;
            if (polls >= MAX_POLLS) {
                setTimedOut(true);
                return;
            }
            timer = setTimeout(poll, POLL_INTERVAL_MS);
        };

        poll();

        return () => {
            cancelled = true;
            clearTimeout(timer);
        };
    }, [subscribed, setUser]);

    if (subscribed) {
        return (
            <section className="flex flex-col gap-4 text-color">
                <h1 className="text-2xl md:text-3xl font-semibold">You're subscribed</h1>
                <p className="text-gray-600">Thanks for subscribing. You can manage your subscription from Membership.</p>
                {
                    subscriberStep && (
                        <div>
                            <Link to={docsPath(subscriberStep.slug)} className="btn text-[15px] fastapi-color-bg surface-color font-medium rounded-lg px-6">
                                Read the {subscriberStep.title} guide
                            </Link>
                        </div>
                    )
                }
            </section>
        );
    }

    if (timedOut) {
        return (
            <section className="flex flex-col gap-4 text-color">
                <h1 className="text-2xl md:text-3xl font-semibold">Still confirming your subscription</h1>
                <p className="text-gray-600">
                    Your payment went through, but we haven't confirmed your subscription yet. Refresh this page in a
                    minute, or check <Link to="/membership" className="underline">Membership</Link>.
                </p>
            </section>
        );
    }

    return (
        <section className="flex flex-col items-start gap-4 text-color">
            <h1 className="text-2xl md:text-3xl font-semibold">Confirming your subscription</h1>
            <Loading size="md" />
        </section>
    );
};
