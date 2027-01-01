import csv
import io
import secrets

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import require_role
from app.core.security import get_password_hash
from app.models import User, UserRole
from app.schemas.admin import (
    UserCreate, UserOut, UserCreatedOut, StatusUpdate,
    PasswordResetIn, PasswordResetOut, ImportReport, ImportedUser,
)

router = APIRouter(prefix="/users", tags=["Accounts (Coordinator)"])

MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_CSV_ROWS = 2000
IMPORTABLE_ROLES = {UserRole.STUDENT, UserRole.ADVISOR}  # FR-AUTH-03


def _temp_password() -> str:
    return secrets.token_urlsafe(9)


def _row_error(exc: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors())


@router.get("", response_model=list[UserOut])
async def list_users(
    role: UserRole | None = Query(default=None),
    q: str | None = Query(default=None, description="Search name or email"),
    is_active: bool | None = Query(default=None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role([UserRole.COORDINATOR])),
):
    stmt = select(User).order_by(User.id.desc()).limit(limit).offset(offset)
    if role is not None:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.full_name.ilike(like), User.email.ilike(like)))
    return [UserOut.model_validate(u) for u in (await db.execute(stmt)).scalars().all()]


@router.post("", response_model=UserCreatedOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreate,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role([UserRole.COORDINATOR])),
):
    email = payload.email.strip().lower()
    dup = (await db.execute(select(User.id).where(func.lower(User.email) == email))).first()
    if dup:
        raise HTTPException(status.HTTP_409_CONFLICT, f"An account with {email} already exists.")

    temp = payload.password or _temp_password()
    user = User(
        full_name=payload.full_name.strip(),
        email=email,
        password_hash=get_password_hash(temp),
        role=payload.role,
        max_teams=payload.max_teams,
        is_active=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return UserCreatedOut(
        user=UserOut.model_validate(user),
        temp_password=None if payload.password else temp,
    )


@router.patch("/{user_id}/status", response_model=UserOut)
async def set_status(
    user_id: int,
    payload: StatusUpdate,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role([UserRole.COORDINATOR])),
):
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found.")

    if not payload.is_active:
        if user.id == actor.id:
            raise HTTPException(status.HTTP_409_CONFLICT, "You cannot deactivate your own account.")
        if user.role == UserRole.COORDINATOR:
            others = (await db.execute(
                select(func.count()).select_from(User).where(
                    User.role == UserRole.COORDINATOR, User.is_active.is_(True), User.id != user.id
                )
            )).scalar_one()
            if others == 0:
                raise HTTPException(status.HTTP_409_CONFLICT, "Cannot deactivate the last active Coordinator.")

    user.is_active = payload.is_active
    await db.commit()
    await db.refresh(user)
    return UserOut.model_validate(user)


@router.post("/{user_id}/reset-password", response_model=PasswordResetOut)
async def reset_password(
    user_id: int,
    payload: PasswordResetIn,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role([UserRole.COORDINATOR])),
):
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found.")
    temp = payload.new_password or _temp_password()
    user.password_hash = get_password_hash(temp)
    await db.commit()
    return PasswordResetOut(email=user.email, temp_password=temp)


@router.get("/import-template.csv")
async def import_template(actor: User = Depends(require_role([UserRole.COORDINATOR]))):
    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM for Excel
    w = csv.writer(buf)
    w.writerow(["full_name", "email", "role", "password", "max_teams"])
    w.writerow(["Abebe Kebede", "abebe@amu.edu.et", "STUDENT", "", ""])
    w.writerow(["Dr. Alemu Bekele", "alemu@amu.edu.et", "ADVISOR", "", "6"])
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="users_import_template.csv"'},
    )


@router.post("/import", response_model=ImportReport, status_code=status.HTTP_201_CREATED)
async def import_users(
    response: Response,
    file: UploadFile = File(...),
    dry_run: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role([UserRole.COORDINATOR])),
):
    raw = await file.read()
    if len(raw) > MAX_CSV_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "CSV file too large (max 2 MB).")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(422, "CSV must be UTF-8 encoded.")

    reader = csv.DictReader(io.StringIO(text))
    headers = {(h or "").strip().lower() for h in (reader.fieldnames or [])}
    missing = {"full_name", "email", "role"} - headers
    if missing:
        raise HTTPException(422, f"Missing required column(s): {', '.join(sorted(missing))}")

    rows = list(reader)
    if not rows:
        raise HTTPException(422, "The CSV contains no data rows.")
    if len(rows) > MAX_CSV_ROWS:
        raise HTTPException(422, f"Too many rows (max {MAX_CSV_ROWS}).")

    errors: list[dict] = []
    prepared: list[tuple[UserCreate, str | None]] = []
    seen: set[str] = set()

    for line, row in enumerate(rows, start=2):  # line 1 is the header
        clean = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        email = clean.get("email", "").lower()
        try:
            item = UserCreate(
                full_name=clean.get("full_name", ""),
                email=email,
                role=clean.get("role", "").upper(),
                password=clean.get("password") or None,
                max_teams=int(clean["max_teams"]) if clean.get("max_teams") else 6,
            )
        except ValidationError as exc:
            errors.append({"line": line, "email": email, "error": _row_error(exc)})
            continue
        except ValueError:
            errors.append({"line": line, "email": email, "error": "max_teams must be a whole number."})
            continue

        if item.role not in IMPORTABLE_ROLES:
            errors.append({"line": line, "email": email, "error": "CSV may only import STUDENT or ADVISOR accounts."})
            continue
        if email in seen:
            errors.append({"line": line, "email": email, "error": "Duplicate email inside the CSV."})
            continue
        seen.add(email)
        prepared.append((item, item.password))

    if prepared:
        existing = set((await db.execute(
            select(func.lower(User.email)).where(func.lower(User.email).in_(list(seen)))
        )).scalars().all())
        for line, (item, _) in enumerate(prepared, start=2):
            if item.email.lower() in existing:
                errors.append({"line": line, "email": item.email, "error": "Account already exists."})

    if errors:
        raise HTTPException(422, detail={
            "message": "Import rejected. No accounts were created.",
            "error_count": len(errors),
            "errors": errors[:50],
        })

    if dry_run:
        response.status_code = status.HTTP_200_OK
        return ImportReport(dry_run=True, total_rows=len(rows), created=0, users=[])

    created: list[ImportedUser] = []
    for item, supplied_pw in prepared:
        temp = supplied_pw or _temp_password()
        db.add(User(
            full_name=item.full_name.strip(),
            email=item.email.strip().lower(),
            password_hash=get_password_hash(temp),
            role=item.role,
            max_teams=item.max_teams,
            is_active=True,
        ))
        created.append(ImportedUser(
            email=item.email,
            full_name=item.full_name,
            role=item.role,
            temp_password=None if supplied_pw else temp,
        ))
    await db.commit()
    return ImportReport(dry_run=False, total_rows=len(rows), created=len(created), users=created)
