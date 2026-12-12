export interface SubscriptionResponse {
    // active, trialing, past_due, unpaid, incomplete, incomplete_expired, canceled or paused
    status: string;
    current_period_end: string | null;
    // When a scheduled cancellation takes effect, or null if it renews
    cancels_at: string | null;
    started_at: string;
    has_ended: boolean;
}

export interface RedirectUrlResponse {
    url: string;
}
