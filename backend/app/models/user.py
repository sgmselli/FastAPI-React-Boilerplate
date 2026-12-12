from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.orm import relationship
from datetime import datetime, timezone

from app.db.base_class import Base
from app.models.user_profile import UserProfile
from app.models.subscription import Subscription

class User(Base):
    __tablename__ = 'users'

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(100), unique=True, nullable=False, index=True)
    password = Column(String(200), nullable=True)
    google_id = Column(String(200), unique=True, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    password_updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    email_verified_at = Column(DateTime(timezone=True), nullable=True)
    payment_customer_id = Column(String(255), unique=True, nullable=True)

    profile = relationship(
        UserProfile,
        back_populates="user",
        uselist=False,
        lazy="joined",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    subscription = relationship(
        Subscription,
        back_populates="user",
        uselist=False,
        lazy="joined",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def is_email_verified(self) -> bool:
        return self.email_verified_at is not None

    @property
    def is_subscribed(self) -> bool:
        return self.subscription is not None and self.subscription.is_active

    @property
    def display_name(self) -> str:
        if self.profile is not None:
            full_name = " ".join(filter(None, (self.profile.first_name, self.profile.last_name)))
            if full_name:
                return full_name
        return self.email
