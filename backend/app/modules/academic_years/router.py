from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import get_current_user, require_role
from app.models import User, UserRole, AcademicYear
from app.schemas.admin import AcademicYearCreate, AcademicYearOut

router = APIRouter(prefix="/academic-years", tags=["Academic Years"])


@router.get("", response_model=list[AcademicYearOut])
async def list_years(
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role([UserRole.COORDINATOR])),
):
    rows = (await db.execute(select(AcademicYear).order_by(AcademicYear.start_date.desc()))).scalars().all()
    return [AcademicYearOut.model_validate(y) for y in rows]


@router.get("/active", response_model=AcademicYearOut | None)
async def active_year(
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    y = (await db.execute(
        select(AcademicYear).where(AcademicYear.is_active.is_(True)).order_by(AcademicYear.id.desc()).limit(1)
    )).scalar_one_or_none()
    return AcademicYearOut.model_validate(y) if y else None


@router.post("", response_model=AcademicYearOut, status_code=status.HTTP_201_CREATED)
async def create_year(
    payload: AcademicYearCreate,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role([UserRole.COORDINATOR])),
):
    label = payload.label.strip()
    dup = (await db.execute(select(AcademicYear.id).where(AcademicYear.label == label))).first()
    if dup:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Academic year '{label}' already exists.")
    year = AcademicYear(
        label=label,
        start_date=payload.start_date,
        end_date=payload.end_date,
        is_active=False,  # activate explicitly
    )
    db.add(year)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Invalid or duplicate academic year.")
    await db.refresh(year)
    return AcademicYearOut.model_validate(year)


@router.post("/{year_id}/activate", response_model=AcademicYearOut)
async def activate_year(
    year_id: int,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role([UserRole.COORDINATOR])),
):
    year = (await db.execute(select(AcademicYear).where(AcademicYear.id == year_id))).scalar_one_or_none()
    if not year:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Academic year not found.")

    # Order matters: clear the current active year first, then set the new one.
    await db.execute(update(AcademicYear).where(AcademicYear.is_active.is_(True)).values(is_active=False))
    await db.flush()
    year.is_active = True
    await db.commit()
    await db.refresh(year)
    return AcademicYearOut.model_validate(year)
