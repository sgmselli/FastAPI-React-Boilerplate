from datetime import datetime

from pydantic import BaseModel

class SubscriptionResponse(BaseModel):
    status: str
    current_period_end: datetime | None
    cancel_at_period_end: bool
    started_at: datetime

    model_config = {"from_attributes": True}

class RedirectUrlResponse(BaseModel):
    url: str
