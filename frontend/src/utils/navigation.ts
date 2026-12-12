// Leaves the app for an external page, e.g. Stripe Checkout. Its own module so tests can mock it.
export const redirectTo = (url: string): void => {
    window.location.assign(url);
};
