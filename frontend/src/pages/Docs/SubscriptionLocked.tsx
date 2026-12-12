import { Lock } from "lucide-react";

import { SubscribeButton } from "../../components/Billing/BillingButtons";
import { useAuth } from "../../contexts/auth";
import { subscriptionState, SUBSCRIPTION_PRICE } from "../../utils/billing";

export const SubscriptionLocked: React.FC = () => {

    const { user } = useAuth();

    const paymentFailed = subscriptionState(user) === "payment_failed";

    return (
        <div className="flex flex-col items-start gap-4 rounded-lg border border-gray-200 bg-gray-50 px-6 py-6">
            <div className="flex items-center gap-2 font-semibold">
                <Lock className="h-5 w-5" aria-hidden="true" />
                This guide is for subscribers
            </div>
            {
                paymentFailed ? (
                    <p className="text-gray-600">
                        Your last payment didn't go through. Check your email from Stripe to pay it and unlock this guide.
                    </p>
                ) : (
                    <>
                        <p className="text-gray-600">
                            Subscribe for {SUBSCRIPTION_PRICE} to unlock it. You can cancel anytime from Membership.
                        </p>
                        <SubscribeButton />
                    </>
                )
            }
        </div>
    );
};
