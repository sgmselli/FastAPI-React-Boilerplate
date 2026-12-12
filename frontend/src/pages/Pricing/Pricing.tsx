import { Link } from "react-router-dom";
import { Check, X } from "lucide-react";

import { SubscribeButton } from "../../components/Billing/BillingButtons";
import { useAuth } from "../../contexts/auth";
import usePageTitle from "../../hooks/usePageTitle";
import { subscriptionState, SUBSCRIPTION_AMOUNT, SUBSCRIPTION_FULL_AMOUNT } from "../../utils/billing";

interface Feature {
    label: string;
    included: boolean;
    highlight?: boolean;
}

const sharedFeatures: Feature[] = [
    { label: "The full FastAPI + React boilerplate", included: true },
    { label: "Authentication, email and file storage", included: true },
    { label: "Every setup and deployment guide", included: true },
];

const freeFeatures: Feature[] = [...sharedFeatures, { label: "Stripe payments guide", included: false }];
const premiumFeatures: Feature[] = [...sharedFeatures, { label: "Stripe payments guide", included: true, highlight: true }];

const buttonClass = "btn btn-lg w-full text-base font-semibold rounded-lg fastapi-color-bg surface-color border-none";
const disabledButtonClass = "btn btn-lg w-full text-base font-semibold rounded-lg bg-gray-100 text-gray-500 border-none cursor-default";

const FeatureList: React.FC<{ features: Feature[] }> = ({ features }) => (
    <ul className="mt-10 flex flex-col gap-5 text-base sm:text-lg">
        {features.map(({ label, included, highlight }) => (
            <li key={label} className={`flex items-center gap-4 ${included ? "" : "text-gray-400"}`}>
                {included ? (
                    <Check className="h-5 w-5 flex-shrink-0 text-gray-600" aria-label="Included" />
                ) : (
                    <X className="h-5 w-5 flex-shrink-0" aria-label="Not included" />
                )}
                <span className={highlight ? "px-1.5 bg-[#05998B]/15 rounded" : ""}>{label}</span>
            </li>
        ))}
    </ul>
);

const StatusButton: React.FC<{ label: string }> = ({ label }) => (
    <button type="button" disabled className={disabledButtonClass}>{label}</button>
);

const FreePlanAction: React.FC = () => {
    const { user, loadingUser } = useAuth();

    if (loadingUser) return <StatusButton label="Get started" />;
    if (!user) return <Link to="/register" className={buttonClass}>Get started</Link>;
    return <StatusButton label={user.is_subscribed ? "Subscribed" : "Current plan"} />;
};

const PremiumPlanAction: React.FC = () => {
    const { user, loadingUser } = useAuth();

    if (loadingUser) return <StatusButton label="Upgrade plan" />;
    if (!user) return <Link to="/register" className={buttonClass}>Get premium</Link>;

    switch (subscriptionState(user)) {
        case "active":
            return <StatusButton label="Subscribed" />;
        case "payment_failed":
            // Checkout is blocked - Stripe's email has the link to pay
            return <StatusButton label="Payment overdue" />;
        case "none":
            return <SubscribeButton label="Upgrade plan" ariaLabel="Upgrade plan" fullWidth />;
    }
};

export const Pricing: React.FC = () => {

    usePageTitle("Pricing");

    return (
        <div className="flex flex-col items-center text-color mt-16 mb-24">
            <h1 className="text-5xl md:text-7xl font-extrabold tracking-tight text-center">Pricing</h1>
            <p className="mt-6 text-lg text-center text-gray-700">Start for free. Upgrade when you're ready to take payments.</p>

            <div className="mt-16 w-full max-w-5xl grid grid-cols-1 lg:grid-cols-2 gap-10">
                <section aria-label="Free plan" className="flex flex-col rounded-2xl surface-color-bg shadow-lg p-6 sm:p-12">
                    <div className="flex items-end gap-2 sm:gap-3">
                        <span className="text-4xl sm:text-5xl font-extrabold tracking-tight">Free</span>
                    </div>
                    <FeatureList features={freeFeatures} />
                    <div className="mt-auto pt-12">
                        <FreePlanAction />
                        <p className="mt-4 text-center text-gray-600">No payment needed</p>
                    </div>
                </section>

                <section aria-label="Premium plan" className="relative flex flex-col rounded-2xl surface-color-bg shadow-lg border-2 border-[#05998B] p-6 pt-10 sm:p-12">
                    <span className="absolute -top-4 left-1/2 -translate-x-1/2 px-4 py-1 rounded-full fastapi-color-bg surface-color text-sm font-bold tracking-wide whitespace-nowrap">
                        RECOMMENDED
                    </span>
                    <div className="flex items-end gap-2 sm:gap-3">
                        <s className="text-lg sm:text-xl font-bold text-gray-500 mb-1" aria-label={`Was ${SUBSCRIPTION_FULL_AMOUNT}`}>
                            {SUBSCRIPTION_FULL_AMOUNT}
                        </s>
                        <span className="text-4xl sm:text-5xl font-extrabold tracking-tight">{SUBSCRIPTION_AMOUNT}</span>
                        <span className="text-gray-500 font-semibold mb-1">/month</span>
                    </div>
                    <FeatureList features={premiumFeatures} />
                    <div className="mt-auto pt-12">
                        <PremiumPlanAction />
                        <p className="mt-4 text-center text-gray-600">Billed monthly. Cancel anytime.</p>
                    </div>
                </section>
            </div>
        </div>
    );
};
