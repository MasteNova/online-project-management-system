from datetime import datetime

from pydantic import BaseModel, Field, NaiveDatetime, field_validator


class DefenseIn(BaseModel):
    start_time: NaiveDatetime  # campus local time
    room: str = Field(max_length=50)
    internal_examiner: str = Field(max_length=100)
    external_examiner: str = Field(max_length=100)

    @field_validator("room", "internal_examiner", "external_examiner")
    @classmethod
    def clean(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Must not be blank.")
        return v


class MarkIn(BaseModel):
    team_id: int
    advisor_score: float = Field(ge=0, allow_inf_nan=False)
    internal_score: float = Field(ge=0, allow_inf_nan=False)
    external_score: float = Field(ge=0, allow_inf_nan=False)


class BulkMarksIn(BaseModel):
    rows: list[MarkIn] = Field(min_length=1, max_length=200)


class FinalizeIn(BaseModel):
    team_ids: list[int] = Field(min_length=1, max_length=200)
    confirm: bool = False


class MarkRow(BaseModel):
    team_id: int
    team_name: str
    title: str | None
    advisor_name: str | None
    members: list[str]
    start_time: datetime | None
    room: str | None
    internal_examiner: str | None
    external_examiner: str | None
    advisor_score: float | None
    internal_score: float | None
    external_score: float | None
    total_score: float | None
    status: str | None
    finalized_at: datetime | None


class ArchiveOut(BaseModel):
    team_id: int
    team_name: str
    year_label: str
    title: str | None
    abstract: str | None
    keywords: str | None
    advisor_name: str | None
    members: list[str]
    total_score: float
    finalized_at: datetime
    final_url: str | None
    final_submission_id: int | None
