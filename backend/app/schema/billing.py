from datetime import datetime

from pydantic import BaseModel

class SubscriptionResponse(BaseModel):
    status: str
    current_period_end: datetime | None
    cancels_at: datetime | None
    started_at: datetime
    has_ended: bool

    model_config = {"from_attributes": True}

class RedirectUrlResponse(BaseModel):
    url: str
