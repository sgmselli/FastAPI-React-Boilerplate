import type { UserResponse } from "../types/user";

// Display only - the amount charged is the Stripe price set by STRIPE_PRICE_ID
export const SUBSCRIPTION_AMOUNT = "£9.99";
export const SUBSCRIPTION_FULL_AMOUNT = "£15";
export const SUBSCRIPTION_PRICE = `${SUBSCRIPTION_AMOUNT}/month`;

// payment_failed: not ended, so checkout is blocked, but not active either
export type SubscriptionState = "none" | "active" | "payment_failed";

export const subscriptionState = (user: UserResponse | null): SubscriptionState => {
    if (user?.is_subscribed) return "active";
    const subscription = user?.subscription;
    return subscription && !subscription.has_ended ? "payment_failed" : "none";
};

export const formatDate = (iso: string): string =>
    new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
