from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.db import get_db
from app.core.deps import require_role
from app.models import (
    User, UserRole, AcademicYear, Team, TeamMember, ProjectTitle, TitleStatus,
    AdvisorAssignmentHistory,
)
from app.schemas.advisors import (
    AdvisorWorkloadOut, CapacityUpdate, AssignmentIn, AssignmentOut,
    AssignableTeamOut, AssignmentHistoryOut, AdvisorTeamOut,
)

from app.models import Mark, MarkStatus

router = APIRouter(tags=["Advisors & Assignments"])


async def _active_year(db: AsyncSession) -> AcademicYear:
    year = (await db.execute(
        select(AcademicYear).where(AcademicYear.is_active.is_(True))
        .order_by(AcademicYear.id.desc()).limit(1)
    )).scalar_one_or_none()
    if not year:
        raise HTTPException(status.HTTP_409_CONFLICT, "No active academic year. Ask the Coordinator to activate one.")
    return year


async def _counts_by_advisor(db: AsyncSession, year_id: int) -> dict[int, int]:
    rows = (await db.execute(
        select(Team.advisor_id, func.count())
        .where(Team.academic_year_id == year_id, Team.advisor_id.is_not(None))
        .group_by(Team.advisor_id)
    )).all()
    return {aid: c for aid, c in rows}


def _workload_row(u: User, count: int) -> AdvisorWorkloadOut:
    return AdvisorWorkloadOut(
        id=u.id,
        full_name=u.full_name,
        email=u.email,
        is_active=u.is_active,
        max_teams=u.max_teams,
        assigned_count=count,
        remaining=u.max_teams - count,
        over_capacity=count > u.max_teams,
    )


# ---------- FR-ADV-02: live workload ----------
@router.get("/advisors/workload", response_model=list[AdvisorWorkloadOut])
async def workload(
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role([UserRole.COORDINATOR])),
):
    year = await _active_year(db)
    advisors = (await db.execute(
        select(User).where(User.role == UserRole.ADVISOR).order_by(User.full_name, User.id)
    )).scalars().all()
    counts = await _counts_by_advisor(db, year.id)
    return [_workload_row(u, counts.get(u.id, 0)) for u in advisors]


# ---------- FR-ADV-01: per-advisor capacity override ----------
@router.patch("/advisors/{advisor_id}/capacity", response_model=AdvisorWorkloadOut)
async def set_capacity(
    advisor_id: int,
    payload: CapacityUpdate,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role([UserRole.COORDINATOR])),
):
    advisor = (await db.execute(select(User).where(User.id == advisor_id))).scalar_one_or_none()
    if not advisor or advisor.role != UserRole.ADVISOR:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Advisor not found.")
    advisor.max_teams = payload.max_teams
    await db.commit()
    year = await _active_year(db)
    counts = await _counts_by_advisor(db, year.id)
    return _workload_row(advisor, counts.get(advisor.id, 0))


# ---------- Tab 2 support: teams + eligibility ----------
@router.get("/assignments/teams", response_model=list[AssignableTeamOut])
async def assignable_teams(
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role([UserRole.COORDINATOR])),
):
    year = await _active_year(db)
    teams = (await db.execute(
        select(Team).where(Team.academic_year_id == year.id).order_by(Team.id)
    )).scalars().all()
    if not teams:
        return []
    ids = [t.id for t in teams]
    titles = dict((await db.execute(
        select(ProjectTitle.team_id, ProjectTitle.title_text)
        .where(ProjectTitle.team_id.in_(ids), ProjectTitle.status == TitleStatus.APPROVED)
    )).all())
    member_counts = dict((await db.execute(
        select(TeamMember.team_id, func.count())
        .where(TeamMember.team_id.in_(ids)).group_by(TeamMember.team_id)
    )).all())
    advisor_ids = {t.advisor_id for t in teams if t.advisor_id}
    names = dict((await db.execute(
        select(User.id, User.full_name).where(User.id.in_(advisor_ids))
    )).all()) if advisor_ids else {}
    return [
        AssignableTeamOut(
            team_id=t.id,
            team_name=t.team_name,
            year_label=year.label,
            approved_title=titles.get(t.id),
            advisor_id=t.advisor_id,
            advisor_name=names.get(t.advisor_id),
            member_count=member_counts.get(t.id, 0),
            eligible=t.id in titles,
        )
        for t in teams
    ]


# ---------- FR-ADV-03 + UC-03 + NFR-REL-01: assign / reassign ----------
@router.post("/assignments", response_model=AssignmentOut)
async def assign_advisor(
    payload: AssignmentIn,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role([UserRole.COORDINATOR])),
):
    year = await _active_year(db)

    # Row lock serializes concurrent assignments to the same team.
    team = (await db.execute(
        select(Team).where(Team.id == payload.team_id).with_for_update()
    )).scalar_one_or_none()
    if not team:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Team not found.")
    if team.academic_year_id != year.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Team belongs to a different academic year.")

    if (await db.execute(select(Mark.id).where(Mark.team_id == team.id, Mark.status == MarkStatus.FINALIZED))).first():
        raise HTTPException(409, "Marks are finalized. This project is locked.")

    approved = (await db.execute(
        select(ProjectTitle.id).where(
            ProjectTitle.team_id == team.id, ProjectTitle.status == TitleStatus.APPROVED
        )
    )).first()
    if not approved:
        raise HTTPException(status.HTTP_409_CONFLICT, "Team has no APPROVED title yet (FR-ADV-03).")

    advisor = (await db.execute(select(User).where(User.id == payload.advisor_id))).scalar_one_or_none()
    if not advisor:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Advisor not found.")
    if advisor.role != UserRole.ADVISOR:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Selected user is not an ADVISOR.")
    if not advisor.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Advisor account is deactivated (UC-03).")
    if team.advisor_id == advisor.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "This advisor is already assigned to the team.")

    counts = await _counts_by_advisor(db, year.id)
    count_before = counts.get(advisor.id, 0)
    warning = count_before >= advisor.max_teams  # PRD: warn, do not block

    prev_id = team.advisor_id
    prev_name = None
    if prev_id:
        prev_name = (await db.execute(select(User.full_name).where(User.id == prev_id))).scalar_one_or_none()

    note = (payload.note or "").strip() or None
    entry = AdvisorAssignmentHistory(
        team_id=team.id,
        old_advisor_id=prev_id,
        new_advisor_id=advisor.id,
        actor_id=actor.id,
        note=note,
    )
    db.add(entry)
    team.advisor_id = advisor.id
    await db.commit()  # history + assignment commit atomically

    return AssignmentOut(
        team_id=team.id,
        team_name=team.team_name,
        advisor_id=advisor.id,
        advisor_name=advisor.full_name,
        previous_advisor_id=prev_id,
        previous_advisor_name=prev_name,
        assigned_count=count_before + 1,
        max_teams=advisor.max_teams,
        capacity_warning=warning,
        note=note,
        assigned_at=entry.created_at,
    )


# ---------- NFR-REL-01: audit view ----------
@router.get("/assignments/history", response_model=list[AssignmentHistoryOut])
async def assignment_history(
    team_id: int | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role([UserRole.COORDINATOR])),
):
    Old, New, Actor = aliased(User), aliased(User), aliased(User)
    H = AdvisorAssignmentHistory
    stmt = (
        select(H, Team.team_name, Old.full_name, New.full_name, Actor.full_name)
        .join(Team, Team.id == H.team_id)
        .outerjoin(Old, Old.id == H.old_advisor_id)
        .join(New, New.id == H.new_advisor_id)
        .join(Actor, Actor.id == H.actor_id)
    )
    if team_id is not None:
        stmt = stmt.where(H.team_id == team_id)
    rows = (await db.execute(stmt.order_by(H.created_at.desc(), H.id.desc()).limit(100))).all()
    return [
        AssignmentHistoryOut(
            id=h.id,
            team_id=h.team_id,
            team_name=team_name,
            old_advisor_id=h.old_advisor_id,
            old_advisor_name=old_name,
            new_advisor_id=h.new_advisor_id,
            new_advisor_name=new_name,
            actor_id=h.actor_id,
            actor_name=actor_name,
            note=h.note,
            created_at=h.created_at,
        )
        for (h, team_name, old_name, new_name, actor_name) in rows
    ]


# ---------- Advisor workspace: my assigned teams ----------
@router.get("/assignments/my-teams", response_model=list[AdvisorTeamOut])
async def my_teams(
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role([UserRole.ADVISOR])),
):
    year = await _active_year(db)
    teams = (await db.execute(
        select(Team).where(Team.academic_year_id == year.id, Team.advisor_id == actor.id).order_by(Team.id)
    )).scalars().all()
    if not teams:
        return []
    ids = [t.id for t in teams]
    titles = dict((await db.execute(
        select(ProjectTitle.team_id, ProjectTitle.title_text)
        .where(ProjectTitle.team_id.in_(ids), ProjectTitle.status == TitleStatus.APPROVED)
    )).all())
    member_counts = dict((await db.execute(
        select(TeamMember.team_id, func.count())
        .where(TeamMember.team_id.in_(ids)).group_by(TeamMember.team_id)
    )).all())
    return [
        AdvisorTeamOut(
            team_id=t.id,
            team_name=t.team_name,
            year_label=year.label,
            approved_title=titles.get(t.id),
            member_count=member_counts.get(t.id, 0),
        )
        for t in teams
    ]
