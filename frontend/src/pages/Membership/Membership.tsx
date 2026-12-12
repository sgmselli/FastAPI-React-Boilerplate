import { useEffect, useState } from "react";

import { cancelSubscription, resumeSubscription } from "../../api/billing";
import { SubscribeButton } from "../../components/Billing/BillingButtons";
import { useAuth } from "../../contexts/auth";
import { useToast } from "../../contexts/toast";
import usePageTitle from "../../hooks/usePageTitle";
import { parseApiError } from "../../utils/apiErrors";
import { formatDate, subscriptionState, SUBSCRIPTION_PRICE } from "../../utils/billing";
import type { UserResponse } from "../../types/user";

const primaryButtonClass = "btn text-[15px] fastapi-color-bg surface-color font-medium rounded-lg px-6";
const secondaryButtonClass = "btn btn-outline text-[15px] font-medium rounded-lg px-6";

export const Membership: React.FC = () => {

    usePageTitle("Membership");

    const { user, setUser } = useAuth();
    const { showToast } = useToast();
    const subscription = user?.subscription ?? null;

    const [confirmingCancel, setConfirmingCancel] = useState<boolean>(false);
    const [updating, setUpdating] = useState<boolean>(false);
    const [error, setError] = useState<string | null>(null);

    // Escape closes the dialog, like a native one
    useEffect(() => {
        if (!confirmingCancel) return;

        const handleKeyDown = (event: KeyboardEvent) => {
            if (event.key === "Escape" && !updating) setConfirmingCancel(false);
        };
        document.addEventListener("keydown", handleKeyDown);
        return () => document.removeEventListener("keydown", handleKeyDown);
    }, [confirmingCancel, updating]);

    const updateSubscription = async (request: () => Promise<UserResponse>, success: string, fallback: string) => {
        setUpdating(true);
        setError(null);

        try {
            setUser(await request());
            showToast(success);
            setConfirmingCancel(false);
        } catch (err: unknown) {
            const { message } = parseApiError(err, fallback);
            setError(message ?? fallback);
        } finally {
            setUpdating(false);
        }
    };

    const handleCancel = () =>
        updateSubscription(cancelSubscription, "Your subscription has been cancelled.", "Failed to cancel your subscription.");

    const handleResume = () =>
        updateSubscription(resumeSubscription, "Your subscription will renew as normal.", "Failed to resume your subscription.");

    const renderBody = () => {
        const state = subscriptionState(user);

        if (state === "none" || !subscription) {
            return (
                <>
                    <p className="text-[15px] text-gray-600">You're not subscribed.</p>
                    <SubscribeButton />
                </>
            );
        }

        if (state === "payment_failed") {
            return (
                <p className="text-[15px] text-gray-600">
                    Your last payment didn't go through. Check your email from Stripe to pay it and keep your subscription.
                </p>
            );
        }

        const periodEnd = subscription.current_period_end ? formatDate(subscription.current_period_end) : null;

        return (
            <>
                <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-[15px]">
                    <dt className="text-gray-500">Plan</dt>
                    <dd>{SUBSCRIPTION_PRICE}</dd>
                    <dt className="text-gray-500">Subscribed since</dt>
                    <dd>{formatDate(subscription.started_at)}</dd>
                    {
                        subscription.cancels_at ? (
                            <>
                                <dt className="text-gray-500">Ends on</dt>
                                <dd>{formatDate(subscription.cancels_at)}</dd>
                            </>
                        ) : periodEnd && (
                            <>
                                <dt className="text-gray-500">Renews on</dt>
                                <dd>{periodEnd}</dd>
                            </>
                        )
                    }
                </dl>

                {
                    error && !confirmingCancel && (
                        <p className="text-error">{error}</p>
                    )
                }

                <div>
                    {
                        subscription.cancels_at ? (
                            <button
                                type="button"
                                onClick={handleResume}
                                disabled={updating}
                                className={`${primaryButtonClass} ${updating ? "opacity-50" : ""}`}
                                aria-label="Resume subscription button"
                            >
                                Resume subscription
                            </button>
                        ) : (
                            <button
                                type="button"
                                onClick={() => { setError(null); setConfirmingCancel(true); }}
                                className={secondaryButtonClass}
                                aria-label="Cancel subscription button"
                            >
                                Cancel subscription
                            </button>
                        )
                    }
                </div>
            </>
        );
    };

    return (
        <section className="flex flex-col mb-16">
            <div className="w-full max-w-2xl flex flex-col gap-10">
                <h1 className="text-2xl md:text-3xl font-semibold text-color">Membership</h1>

                <div className="flex flex-col gap-5 text-color">
                    <div className="flex flex-col gap-1 pb-3 border-b border-gray-200">
                        <h2 className="text-xl font-semibold primary-color">Your plan</h2>
                        <p className="text-[15px] text-gray-500">Manage your plan and payments.</p>
                    </div>
                    {renderBody()}
                </div>
            </div>

            {
                confirmingCancel && subscription && (
                    <div className="modal modal-open" onClick={() => !updating && setConfirmingCancel(false)}>
                        <div
                            className="modal-box flex flex-col gap-5 text-color"
                            role="dialog"
                            aria-modal="true"
                            aria-labelledby="cancel-subscription-title"
                            onClick={(e) => e.stopPropagation()}
                        >
                            <div className="flex flex-col gap-2">
                                <h3 id="cancel-subscription-title" className="text-lg font-semibold">
                                    Cancel your subscription?
                                </h3>
                                <p className="text-[15px] text-gray-600">
                                    {subscription.current_period_end
                                        ? `You'll keep access until ${formatDate(subscription.current_period_end)}, and won't be charged again.`
                                        : "You'll keep access until the end of your billing period, and won't be charged again."}
                                    {" "}You can resume any time before then.
                                </p>
                            </div>

                            {
                                error && (
                                    <p className="text-error">{error}</p>
                                )
                            }

                            <div className="modal-action mt-0">
                                <button
                                    type="button"
                                    onClick={() => setConfirmingCancel(false)}
                                    disabled={updating}
                                    className="btn btn-ghost text-[15px] font-medium rounded-lg"
                                    aria-label="Keep subscription button"
                                >
                                    Keep subscription
                                </button>
                                <button
                                    type="button"
                                    onClick={handleCancel}
                                    disabled={updating}
                                    className={`btn btn-error text-[15px] surface-color font-medium rounded-lg px-6 ${updating ? "opacity-50" : ""}`}
                                    aria-label="Confirm cancel subscription button"
                                >
                                    Cancel subscription
                                </button>
                            </div>
                        </div>
                    </div>
                )
            }
        </section>
    );
};
