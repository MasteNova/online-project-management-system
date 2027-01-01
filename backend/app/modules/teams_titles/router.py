from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_db
from app.core.deps import get_current_user, require_role
from app.models import (
    User, UserRole, AcademicYear, Team, TeamMember, ProjectTitle, TitleStatus,
)
from app.schemas.titles import SimilarTitleOut
from app.schemas.teams_titles import (
    TeamCreate, TeamOut, MemberOut, TitleCreate, TitleOut, TitleDecisionIn,
)

router = APIRouter(tags=["Teams & Titles"])


# ---------- helpers ----------
async def _active_year(db: AsyncSession) -> AcademicYear:
    year = (await db.execute(
        select(AcademicYear).where(AcademicYear.is_active.is_(True)).order_by(AcademicYear.id.desc()).limit(1)
    )).scalar_one_or_none()
    if not year:
        raise HTTPException(status.HTTP_409_CONFLICT, "No active academic year. Ask the Coordinator to activate one.")
    return year


async def _my_team(db: AsyncSession, user: User) -> Team:
    year = await _active_year(db)
    team = (await db.execute(
        select(Team).join(TeamMember, TeamMember.team_id == Team.id)
        .where(Team.academic_year_id == year.id, TeamMember.student_id == user.id)
    )).scalar_one_or_none()
    if not team:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "You are not in a team for the active academic year.")
    return team


async def _team_out(db: AsyncSession, team_id: int) -> TeamOut:
    team = (await db.execute(select(Team).where(Team.id == team_id))).scalar_one()
    year = (await db.execute(select(AcademicYear).where(AcademicYear.id == team.academic_year_id))).scalar_one()
    members = (await db.execute(
        select(User).join(TeamMember, TeamMember.student_id == User.id)
        .where(TeamMember.team_id == team_id).order_by(User.id)
    )).scalars().all()
    advisor_name = None
    if team.advisor_id:
        advisor_name = (await db.execute(select(User.full_name).where(User.id == team.advisor_id))).scalar_one_or_none()
    return TeamOut(
        id=team.id,
        team_name=team.team_name,
        academic_year_id=team.academic_year_id,
        year_label=year.label,
        advisor_id=team.advisor_id,
        advisor_name=advisor_name,
        members=[MemberOut.model_validate(m) for m in members],
    )


async def _title_out(db: AsyncSession, title_id: int) -> TitleOut:
    t, team_name, year_label = (await db.execute(
        select(ProjectTitle, Team.team_name, AcademicYear.label)
        .join(Team, Team.id == ProjectTitle.team_id)
        .join(AcademicYear, AcademicYear.id == Team.academic_year_id)
        .where(ProjectTitle.id == title_id)
    )).one()
    return TitleOut(
        id=t.id,
        team_id=t.team_id,
        team_name=team_name,
        year_label=year_label,
        title_text=t.title_text,
        abstract=t.abstract,
        keywords=t.keywords,
        status=t.status,
        decision_note=t.decision_note,
        decided_by=t.decided_by,
        decided_at=t.decided_at,
        created_at=t.created_at,
    )


# ---------- FR-TITLE-03: similarity ----------
@router.get("/titles/similar", response_model=list[SimilarTitleOut])
async def similar_titles(
    q: str = Query(..., min_length=3, max_length=255),
    threshold: float = Query(settings.SIMILARITY_THRESHOLD, ge=0.0, le=1.0),
    exclude_team_id: int | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    normalized = " ".join(q.lower().split())
    score = func.similarity(func.lower(ProjectTitle.title_text), normalized)
    stmt = (
        select(ProjectTitle, AcademicYear.label, score.label("score"))
        .join(Team, Team.id == ProjectTitle.team_id)
        .join(AcademicYear, AcademicYear.id == Team.academic_year_id)
        .where(score >= threshold)
        .order_by(score.desc())
        .limit(10)
    )
    if exclude_team_id is not None:
        stmt = stmt.where(ProjectTitle.team_id != exclude_team_id)
    rows = (await db.execute(stmt)).all()
    return [
        SimilarTitleOut(
            id=t.id,
            title_text=t.title_text,
            status=t.status.value,
            year_label=yl,
            similarity_pct=round(float(s) * 100, 1),
        )
        for (t, yl, s) in rows
    ]


# ---------- FR-TITLE-01: teams ----------
@router.post("/teams", response_model=TeamOut, status_code=status.HTTP_201_CREATED)
async def create_team(
    payload: TeamCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role([UserRole.STUDENT])),
):
    year = await _active_year(db)
    name = payload.team_name.strip()

    already = (await db.execute(
        select(Team.id).join(TeamMember, TeamMember.team_id == Team.id)
        .where(Team.academic_year_id == year.id, TeamMember.student_id == user.id)
    )).first()
    if already:
        raise HTTPException(status.HTTP_409_CONFLICT, "You already belong to a team in the active academic year.")

    dup_name = (await db.execute(
        select(Team.id).where(Team.academic_year_id == year.id, func.lower(Team.team_name) == name.lower())
    )).first()
    if dup_name:
        raise HTTPException(status.HTTP_409_CONFLICT, "That team name is already taken this academic year.")

    members: list[User] = [user]
    emails = [e.strip().lower() for e in payload.member_emails if e.strip()]
    if emails:
        if len(set(emails)) != len(emails):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Duplicate emails in member list.")
        if user.email.lower() in emails:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "You are already included as the team creator.")
        rows = (await db.execute(select(User).where(func.lower(User.email).in_(emails)))).scalars().all()
        found = {u.email.lower() for u in rows}
        missing = [e for e in emails if e not in found]
        if missing:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Unknown accounts: {', '.join(missing)}")
        for u in rows:
            if u.role != UserRole.STUDENT:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{u.email} is not a STUDENT account.")
            if not u.is_active:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{u.email} is deactivated.")
        busy = (await db.execute(
            select(User.email).join(TeamMember, TeamMember.student_id == User.id)
            .join(Team, Team.id == TeamMember.team_id)
            .where(Team.academic_year_id == year.id, User.id.in_([u.id for u in rows]))
        )).scalars().all()
        if busy:
            raise HTTPException(status.HTTP_409_CONFLICT, f"Already in a team this year: {', '.join(busy)}")
        members.extend(rows)

    if len(members) > settings.MAX_TEAM_MEMBERS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"A team may have at most {settings.MAX_TEAM_MEMBERS} members.")

    team = Team(team_name=name, academic_year_id=year.id)
    db.add(team)
    await db.flush()
    for m in members:
        db.add(TeamMember(team_id=team.id, student_id=m.id))
    await db.commit()
    return await _team_out(db, team.id)


@router.get("/teams/mine", response_model=TeamOut)
async def my_team(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role([UserRole.STUDENT])),
):
    team = await _my_team(db, user)
    return await _team_out(db, team.id)


# ---------- FR-TITLE-02: submission ----------
@router.post("/titles", response_model=TitleOut, status_code=status.HTTP_201_CREATED)
async def submit_title(
    payload: TitleCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role([UserRole.STUDENT])),
):
    team = await _my_team(db, user)
    approved = (await db.execute(
        select(ProjectTitle.id).where(ProjectTitle.team_id == team.id, ProjectTitle.status == TitleStatus.APPROVED)
    )).first()
    if approved:
        raise HTTPException(status.HTTP_409_CONFLICT, "This team already has an APPROVED title. Contact the Coordinator.")

    title = ProjectTitle(
        team_id=team.id,
        title_text=" ".join(payload.title_text.split()),
        abstract=payload.abstract.strip(),
        keywords=", ".join(k.strip() for k in payload.keywords.split(",") if k.strip()),
        status=TitleStatus.PENDING,
    )
    db.add(title)
    await db.commit()
    await db.refresh(title)
    return await _title_out(db, title.id)


@router.get("/titles/mine", response_model=list[TitleOut])
async def my_titles(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role([UserRole.STUDENT])),
):
    team = await _my_team(db, user)
    ids = (await db.execute(
        select(ProjectTitle.id).where(ProjectTitle.team_id == team.id).order_by(ProjectTitle.created_at.desc())
    )).scalars().all()
    return [await _title_out(db, i) for i in ids]


# ---------- FR-TITLE-04: coordinator queue + decision ----------
@router.get("/titles/queue", response_model=list[TitleOut])
async def title_queue(
    status_filter: TitleStatus | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role([UserRole.COORDINATOR])),
):
    stmt = select(ProjectTitle.id).order_by(ProjectTitle.created_at.desc()).limit(100)
    if status_filter is not None:
        stmt = stmt.where(ProjectTitle.status == status_filter)
    ids = (await db.execute(stmt)).scalars().all()
    return [await _title_out(db, i) for i in ids]


@router.patch("/titles/{title_id}/decision", response_model=TitleOut)
async def decide_title(
    title_id: int,
    payload: TitleDecisionIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role([UserRole.COORDINATOR])),
):
    title = (await db.execute(select(ProjectTitle).where(ProjectTitle.id == title_id))).scalar_one_or_none()
    if not title:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Title not found.")

    note = (payload.decision_note or "").strip()
    if payload.status != TitleStatus.APPROVED and not note:
        raise HTTPException(422, "A comment is required for NEEDS_EDIT and REJECTED decisions (FR-TITLE-04).")

    if payload.status == TitleStatus.APPROVED:
        other = (await db.execute(
            select(ProjectTitle.id).where(
                ProjectTitle.team_id == title.team_id,
                ProjectTitle.status == TitleStatus.APPROVED,
                ProjectTitle.id != title.id,
            )
        )).first()
        if other:
            raise HTTPException(status.HTTP_409_CONFLICT, f"Team already has an approved title (#{other[0]}).")

    title.status = payload.status
    title.decision_note = note or None
    title.decided_by = user.id
    title.decided_at = datetime.utcnow()
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Team already has an approved title.")
    return await _title_out(db, title.id)
