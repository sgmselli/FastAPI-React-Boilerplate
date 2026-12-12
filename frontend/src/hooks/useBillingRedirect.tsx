import { useState } from "react";

import { parseApiError } from "../utils/apiErrors";
import { redirectTo } from "../utils/navigation";

// Creates a Stripe session and sends the browser to it. Stays "redirecting" on
// success, as the page is about to unload.
export default function useBillingRedirect(createSession: () => Promise<string>, fallbackError: string) {
    const [redirecting, setRedirecting] = useState<boolean>(false);
    const [error, setError] = useState<string | null>(null);

    const start = async () => {
        setRedirecting(true);
        setError(null);

        try {
            redirectTo(await createSession());
        } catch (err: unknown) {
            const { message } = parseApiError(err, fallbackError);
            setError(message ?? fallbackError);
            setRedirecting(false);
        }
    };

    return { start, redirecting, error };
}
