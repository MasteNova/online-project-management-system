from pydantic import BaseModel, ConfigDict, EmailStr
from app.models import UserRole


class ActiveYearOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    label: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    email: str
    role: UserRole
    active_year: ActiveYearOut | None = None
