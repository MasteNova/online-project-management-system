from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_db
from app.core.deps import get_current_user
from app.core.security import verify_password, create_access_token, get_password_hash
from app.models import User, UserRole, AcademicYear
from app.schemas.auth import LoginRequest, UserResponse, ActiveYearOut

router = APIRouter(prefix="/auth", tags=["Authentication"])


async def _profile(db: AsyncSession, user: User) -> UserResponse:
    year = (await db.execute(
        select(AcademicYear).where(AcademicYear.is_active.is_(True))
        .order_by(AcademicYear.id.desc()).limit(1)
    )).scalar_one_or_none()
    return UserResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        active_year=ActiveYearOut.model_validate(year) if year else None,
    )


@router.post("/login", response_model=UserResponse)
async def login(response: Response, login_data: LoginRequest, db: AsyncSession = Depends(get_db)):
    email = login_data.email.strip().lower()
    user = (await db.execute(select(User).where(func.lower(User.email) == email))).scalar_one_or_none()

    if not user or not verify_password(login_data.password, user.password_hash):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "User account is deactivated")

    token = create_access_token(
        data={"sub": user.email, "role": user.role.value},
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    response.set_cookie(
        key="access_token",
        value=f"Bearer {token}",
        httponly=True,
        secure=settings.COOKIE_SECURE,  # True in production behind HTTPS
        samesite="lax",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    return await _profile(db, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response):
    response.delete_cookie("access_token")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _profile(db, current_user)


# --- DEV ONLY: remove before production deployment ---
@router.post("/seed-test-user")
async def seed_test_user(db: AsyncSession = Depends(get_db)):
    if not settings.ENABLE_DEV_ENDPOINTS:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    existing = (await db.execute(select(User).where(User.email == "coord@amu.edu.et"))).scalar_one_or_none()
    if existing:
        return {"message": "Test user already exists"}
    db.add(User(
        full_name="Test Coordinator",
        email="coord@amu.edu.et",
        password_hash=get_password_hash("password123"),
        role=UserRole.COORDINATOR,
        is_active=True,
    ))
    await db.commit()
    return {"message": "Test user created. Email: coord@amu.edu.et, Password: password123"}
