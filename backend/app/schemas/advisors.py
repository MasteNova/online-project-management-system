from datetime import datetime
from pydantic import BaseModel, Field


class AdvisorWorkloadOut(BaseModel):
    id: int
    full_name: str
    email: str
    is_active: bool
    max_teams: int
    assigned_count: int
    remaining: int          # may be negative when over capacity
    over_capacity: bool


class CapacityUpdate(BaseModel):
    max_teams: int = Field(ge=1, le=30)


class AssignmentIn(BaseModel):
    team_id: int
    advisor_id: int
    note: str | None = Field(default=None, max_length=500)


class AssignmentOut(BaseModel):
    team_id: int
    team_name: str
    advisor_id: int
    advisor_name: str
    previous_advisor_id: int | None
    previous_advisor_name: str | None
    assigned_count: int     # advisor's count AFTER this assignment
    max_teams: int
    capacity_warning: bool
    note: str | None
    assigned_at: datetime


class AssignableTeamOut(BaseModel):
    team_id: int
    team_name: str
    year_label: str
    approved_title: str | None
    advisor_id: int | None
    advisor_name: str | None
    member_count: int
    eligible: bool          # True only when an APPROVED title exists


class AssignmentHistoryOut(BaseModel):
    id: int
    team_id: int
    team_name: str
    old_advisor_id: int | None
    old_advisor_name: str | None
    new_advisor_id: int
    new_advisor_name: str
    actor_id: int
    actor_name: str
    note: str | None
    created_at: datetime


class AdvisorTeamOut(BaseModel):
    team_id: int
    team_name: str
    year_label: str
    approved_title: str | None
    member_count: int
