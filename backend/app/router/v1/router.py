from fastapi import APIRouter

from app.router.v1 import health, user, user_profile, billing
from app.router.v1.auth import  password_auth, google_auth, password_reset, otp

router = APIRouter()

router.include_router(health.router, prefix="/health", tags=["health"])

router.include_router(user.router, prefix="/user", tags=["user"])
router.include_router(user_profile.router, prefix="/profile", tags=["profile"])
router.include_router(billing.router, prefix="/billing", tags=["billing"])

router.include_router(password_auth.router, prefix="/auth", tags=["auth"])
router.include_router(google_auth.router, prefix="/auth/google", tags=["google_auth"])
router.include_router(password_reset.router, prefix="/auth/password-reset", tags=["password_reset"])
router.include_router(otp.router, prefix="/auth/otp", tags=["otp"])
