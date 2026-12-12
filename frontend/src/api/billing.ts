import type { RedirectUrlResponse } from "../types/billing";
import type { UserResponse } from "../types/user";
import { apiAuth } from "./index";

export async function createCheckoutSession(): Promise<string> {
  const response = await apiAuth.post<RedirectUrlResponse>("/billing/checkout-session");
  return response.data.url;
}

export async function cancelSubscription(): Promise<UserResponse> {
  const response = await apiAuth.post<UserResponse>("/billing/cancel");
  return response.data;
}

export async function resumeSubscription(): Promise<UserResponse> {
  const response = await apiAuth.post<UserResponse>("/billing/resume");
  return response.data;
}
