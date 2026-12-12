import type { UserProfileResponse } from "./userProfile";
import type { SubscriptionResponse } from "./billing";

export interface UserCreateRequest {
    email: string;
    password: string;
    confirmPassword: string;
}

export interface UserLoginRequest {
    email: string;
    password: string;
}

export interface UserResponse {
    id: number;
    email: string;
    // The full profile name, or the email when no name has been set
    display_name: string;
    profile: UserProfileResponse;
    is_subscribed: boolean;
    subscription: SubscriptionResponse | null;
}
