import { createCheckoutSession } from "../../api/billing";
import useBillingRedirect from "../../hooks/useBillingRedirect";
import { SUBSCRIPTION_PRICE } from "../../utils/billing";

interface SubscribeButtonProps {
    label?: string;
    ariaLabel?: string;
    // Fills its container, as on the pricing cards
    fullWidth?: boolean;
}

export const SubscribeButton: React.FC<SubscribeButtonProps> = ({
    label = `Subscribe for ${SUBSCRIPTION_PRICE}`,
    ariaLabel = "Subscribe button",
    fullWidth = false,
}) => {
    const { start, redirecting, error } = useBillingRedirect(createCheckoutSession, "Failed to start checkout.");

    const sizeClass = fullWidth
        ? "btn-lg w-full text-base font-semibold border-none"
        : "text-[15px] font-medium px-6";

    return (
        <div className={`flex flex-col gap-2 ${fullWidth ? "" : "items-start"}`}>
            {
                error && (
                    <p className={`text-error ${fullWidth ? "text-center" : ""}`}>{error}</p>
                )
            }
            <button
                type="button"
                onClick={start}
                disabled={redirecting}
                className={`btn fastapi-color-bg surface-color rounded-lg ${sizeClass} ${redirecting ? "opacity-50" : ""}`}
                aria-label={ariaLabel}
            >
                {label}
            </button>
        </div>
    );
};
