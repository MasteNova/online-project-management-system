from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from app.models import UserRole


# ---------- Academic years ----------
class AcademicYearCreate(BaseModel):
    label: str = Field(min_length=2, max_length=50)
    start_date: datetime
    end_date: datetime

    @field_validator("end_date")
    @classmethod
    def end_after_start(cls, v: datetime, info) -> datetime:
        start = info.data.get("start_date")
        if start and v <= start:
            raise ValueError("end_date must be after start_date.")
        return v


class AcademicYearOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    label: str
    start_date: datetime
    end_date: datetime
    is_active: bool


# ---------- Accounts ----------
class UserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    role: UserRole
    password: str | None = Field(default=None, min_length=8, max_length=72)
    max_teams: int = Field(default=6, ge=1, le=30)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    email: str
    role: UserRole
    max_teams: int
    is_active: bool


class UserCreatedOut(BaseModel):
    user: UserOut
    temp_password: str | None  # shown once, only when auto-generated


class StatusUpdate(BaseModel):
    is_active: bool


class PasswordResetIn(BaseModel):
    new_password: str | None = Field(default=None, min_length=8, max_length=72)


class PasswordResetOut(BaseModel):
    email: str
    temp_password: str


class ImportedUser(BaseModel):
    email: str
    full_name: str
    role: UserRole
    temp_password: str | None


class ImportReport(BaseModel):
    dry_run: bool
    total_rows: int
    created: int
    users: list[ImportedUser]
