from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models import FeedbackDecision, SubmissionStage


class FeedbackIn(BaseModel):
    decision: FeedbackDecision
    comment: str = Field(max_length=5000)

    @field_validator("comment")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("A comment is required.")
        return v.strip()


class FeedbackOut(BaseModel):
    decision: FeedbackDecision
    comment: str
    advisor_name: str
    created_at: datetime


class SubmissionOut(BaseModel):
    id: int
    team_id: int
    team_name: str
    stage: SubmissionStage
    version_no: int
    has_file: bool
    external_url: str | None
    uploaded_by_name: str
    created_at: datetime
    feedback: FeedbackOut | None
