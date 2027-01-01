from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.models import TitleStatus


class TeamCreate(BaseModel):
    team_name: str = Field(min_length=2, max_length=100)
    member_emails: list[str] = Field(default_factory=list, max_length=4)  # creator + 4 = 5


class MemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    email: str


class TeamOut(BaseModel):
    id: int
    team_name: str
    academic_year_id: int
    year_label: str
    advisor_id: int | None
    advisor_name: str | None
    members: list[MemberOut]


class TitleCreate(BaseModel):
    title_text: str = Field(min_length=10, max_length=255)
    abstract: str = Field(min_length=20)
    keywords: str = Field(min_length=3, max_length=255)

    @field_validator("abstract")
    @classmethod
    def abstract_max_250_words(cls, v: str) -> str:
        if len(v.split()) > 250:
            raise ValueError("Abstract must not exceed 250 words (FR-TITLE-02).")
        return v


class TitleOut(BaseModel):
    id: int
    team_id: int
    team_name: str
    year_label: str
    title_text: str
    abstract: str
    keywords: str
    status: TitleStatus
    decision_note: str | None
    decided_by: int | None
    decided_at: datetime | None
    created_at: datetime


class TitleDecisionIn(BaseModel):
    status: TitleStatus
    decision_note: str | None = None

    @field_validator("status")
    @classmethod
    def must_be_a_decision(cls, v: TitleStatus) -> TitleStatus:
        if v == TitleStatus.PENDING:
            raise ValueError("Decision must be APPROVED, NEEDS_EDIT, or REJECTED.")
        return v
