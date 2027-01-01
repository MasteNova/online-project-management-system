"""FR-MARK and FR-ARCH: defense schedule, marks, finalize/lock, archive, CSV."""
import csv
from datetime import datetime, timedelta
from io import StringIO

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_db
from app.core.deps import get_current_user, require_role
from app.models import (
    AcademicYear, Defense, Mark, MarkStatus, ProjectTitle, Submission, SubmissionStage,
    Team, TeamMember, TitleStatus, User, UserRole,
)
from app.schemas.defense import (
    ArchiveOut, BulkMarksIn, DefenseIn, FinalizeIn, MarkRow,
)

if settings.MARK_MAX_ADVISOR + settings.MARK_MAX_INTERNAL + settings.MARK_MAX_EXTERNAL != 100:
    raise RuntimeError("Mark weights must sum to 100 (FR-MARK-02).")

router = APIRouter(tags=["Defense, Marks & Archive"])
coordinator = require_role([UserRole.COORDINATOR])


async def _active_teams(db: AsyncSession, team_ids: list[int]) -> None:
    """Lock active-year teams (in id order, to avoid deadlocks)."""
    found = (await db.execute(
        select(Team.id).join(AcademicYear, AcademicYear.id == Team.academic_year_id)
        .where(Team.id.in_(team_ids), AcademicYear.is_active.is_(True))
        .order_by(Team.id).with_for_update(of=Team)
    )).scalars().all()
    if len(found) != len(set(team_ids)):
        raise HTTPException(404, "Team not found in the active academic year.")


async def _marks(db: AsyncSession, team_ids: list[int]) -> dict[int, Mark]:
    rows = (await db.execute(select(Mark).where(Mark.team_id.in_(team_ids)))).scalars()
    return {m.team_id: m for m in rows}


def _ensure_open(marks) -> None:
    if any(m.status == MarkStatus.FINALIZED for m in marks):
        raise HTTPException(409, "Marks are finalized. This project is locked.")


async def _members(db: AsyncSession, team_ids: list[int]) -> dict[int, list[str]]:
    result: dict[int, list[str]] = {}
    for team_id, name in (await db.execute(
        select(TeamMember.team_id, User.full_name).join(User, User.id == TeamMember.student_id)
        .where(TeamMember.team_id.in_(team_ids)).order_by(User.full_name)
    )).all():
        result.setdefault(team_id, []).append(name)
    return result


async def _mark_rows(db: AsyncSession, team_ids: list[int] | None = None,
                     status: MarkStatus | None = None) -> list[MarkRow]:
    """Eligible teams of the active year: approved title and an advisor."""
    stmt = (
        select(Team, ProjectTitle.title_text, User.full_name, Defense, Mark)
        .join(AcademicYear, AcademicYear.id == Team.academic_year_id)
        .join(ProjectTitle, (ProjectTitle.team_id == Team.id) & (ProjectTitle.status == TitleStatus.APPROVED))
        .join(User, User.id == Team.advisor_id)
        .outerjoin(Defense, Defense.team_id == Team.id)
        .outerjoin(Mark, Mark.team_id == Team.id)
        .where(AcademicYear.is_active.is_(True))
        .order_by(Team.team_name)
    )
    if team_ids is not None:
        stmt = stmt.where(Team.id.in_(team_ids))
    if status:
        stmt = stmt.where(Mark.status == status)
    rows = (await db.execute(stmt)).all()
    members = await _members(db, [r[0].id for r in rows])
    return [MarkRow(
        team_id=t.id, team_name=t.team_name, title=title, advisor_name=advisor,
        members=members.get(t.id, []),
        start_time=d.start_time if d else None, room=d.room if d else None,
        internal_examiner=d.internal_examiner if d else None,
        external_examiner=d.external_examiner if d else None,
        advisor_score=m.advisor_score if m else None,
        internal_score=m.internal_score if m else None,
        external_score=m.external_score if m else None,
        total_score=m.total_score if m else None,
        status=m.status.value if m else None,
        finalized_at=m.finalized_at if m else None,
    ) for t, title, advisor, d, m in rows]


@router.put("/defenses/{team_id}", response_model=MarkRow)
async def schedule(team_id: int, payload: DefenseIn, db: AsyncSession = Depends(get_db),
                   actor: User = Depends(coordinator)):
    await db.execute(text("SELECT pg_advisory_xact_lock(1001)"))  # one booking at a time
    await _active_teams(db, [team_id])
    _ensure_open((await _marks(db, [team_id])).values())
    eligible = await _mark_rows(db, [team_id])
    if not eligible:
        raise HTTPException(409, "The team needs an approved title and an advisor first.")

    advisor = eligible[0].advisor_name.casefold()
    examiners = {payload.internal_examiner.casefold(), payload.external_examiner.casefold()}
    if len(examiners) != 2 or advisor in examiners:
        raise HTTPException(400, "Use two different examiners, neither being the team's advisor.")

    length = timedelta(minutes=settings.DEFENSE_MINUTES)
    start = payload.start_time
    others = (await db.execute(
        select(Defense, User.full_name).join(Team, Team.id == Defense.team_id)
        .join(User, User.id == Team.advisor_id)
        .where(Defense.team_id != team_id,
               Defense.start_time > start - length, Defense.start_time < start + length)
    )).all()
    people = examiners | {advisor}
    for other, other_advisor in others:
        if other.room.casefold() == payload.room.casefold():
            raise HTTPException(409, f"Room {payload.room} is already booked at that time.")
        busy = {n.casefold() for n in (other_advisor, other.internal_examiner, other.external_examiner) if n}
        if people & busy:
            raise HTTPException(409, "An advisor or examiner is already booked at that time.")

    d = (await db.execute(select(Defense).where(Defense.team_id == team_id))).scalar_one_or_none()
    if not d:
        d = Defense(team_id=team_id)
        db.add(d)
    d.defense_date = d.start_time = start
    d.room = payload.room
    d.internal_examiner = payload.internal_examiner
    d.external_examiner = payload.external_examiner
    await db.commit()
    return (await _mark_rows(db, [team_id]))[0]


@router.get("/defenses", response_model=list[MarkRow])
async def list_defenses(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Team.id).join(Defense, Defense.team_id == Team.id)
    if user.role == UserRole.ADVISOR:
        stmt = stmt.where(or_(Team.advisor_id == user.id,
                              Defense.internal_examiner == user.full_name,
                              Defense.external_examiner == user.full_name))
    elif user.role == UserRole.STUDENT:
        stmt = stmt.where(Team.id.in_(select(TeamMember.team_id).where(TeamMember.student_id == user.id)))
    rows = await _mark_rows(db, list((await db.execute(stmt)).scalars()))
    if user.role != UserRole.COORDINATOR:  # never leak scores or drafts through the schedule
        hidden = dict.fromkeys(["advisor_score", "internal_score", "external_score",
                                "total_score", "status", "finalized_at"])
        rows = [r.model_copy(update=hidden) for r in rows]
    return rows


@router.get("/marks", response_model=list[MarkRow])
async def marks_table(status: MarkStatus | None = None, db: AsyncSession = Depends(get_db),
                      actor: User = Depends(coordinator)):
    return await _mark_rows(db, status=status)


@router.put("/marks/bulk", response_model=list[MarkRow])
async def save_marks(payload: BulkMarksIn, db: AsyncSession = Depends(get_db),
                     actor: User = Depends(coordinator)):
    """All rows are saved, or none."""
    ids = [r.team_id for r in payload.rows]
    if len(ids) != len(set(ids)):
        raise HTTPException(400, "A team appears twice.")
    await _active_teams(db, ids)
    marks = await _marks(db, ids)
    _ensure_open(marks.values())
    scheduled = set((await db.execute(select(Defense.team_id).where(Defense.team_id.in_(ids)))).scalars())
    for row in payload.rows:
        if row.team_id not in scheduled:
            raise HTTPException(409, f"Team {row.team_id}: schedule the defense first.")
        if (row.advisor_score > settings.MARK_MAX_ADVISOR
                or row.internal_score > settings.MARK_MAX_INTERNAL
                or row.external_score > settings.MARK_MAX_EXTERNAL):
            raise HTTPException(422, f"Team {row.team_id}: a score exceeds its weight.")
        mark = marks.get(row.team_id)
        if not mark:
            mark = Mark(team_id=row.team_id, status=MarkStatus.DRAFT)
            db.add(mark)
        mark.advisor_score = row.advisor_score
        mark.internal_score = row.internal_score
        mark.external_score = row.external_score
        mark.total_score = round(row.advisor_score + row.internal_score + row.external_score, 2)
    await db.commit()
    return await _mark_rows(db, ids)


@router.post("/marks/finalize", response_model=list[MarkRow])
async def finalize(payload: FinalizeIn, db: AsyncSession = Depends(get_db),
                   actor: User = Depends(coordinator)):
    if not payload.confirm:
        raise HTTPException(400, "Confirmation required: send confirm=true.")
    await _active_teams(db, payload.team_ids)
    marks = await _marks(db, payload.team_ids)
    _ensure_open(marks.values())
    if len(marks) != len(set(payload.team_ids)):
        raise HTTPException(409, "Save marks for every selected team first.")
    for mark in marks.values():
        mark.status = MarkStatus.FINALIZED
        mark.finalized_by = actor.id
        mark.finalized_at = datetime.utcnow()
    await db.commit()
    return await _mark_rows(db, payload.team_ids)


@router.get("/marks/{team_id}", response_model=MarkRow)
async def team_marks(team_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Team members see marks only after finalization."""
    allowed = user.role == UserRole.COORDINATOR
    member = (await db.execute(select(TeamMember.id).where(
        TeamMember.team_id == team_id, TeamMember.student_id == user.id))).first()
    rows = await _mark_rows(db, [team_id]) if (allowed or member) else []
    if not rows or rows[0].status is None or (not allowed and rows[0].status != "FINALIZED"):
        raise HTTPException(404, "No marks available.")
    return rows[0]


async def _archive(db: AsyncSession, q: str | None, year_id: int | None) -> list[ArchiveOut]:
    stmt = (
        select(Team, AcademicYear.label, Mark, ProjectTitle, User.full_name)
        .join(AcademicYear, AcademicYear.id == Team.academic_year_id)
        .join(Mark, Mark.team_id == Team.id)
        .outerjoin(ProjectTitle, (ProjectTitle.team_id == Team.id) & (ProjectTitle.status == TitleStatus.APPROVED))
        .outerjoin(User, User.id == Team.advisor_id)
        .where(Mark.status == MarkStatus.FINALIZED)
        .order_by(Mark.finalized_at.desc())
    )
    if q:
        stmt = stmt.where(or_(ProjectTitle.title_text.icontains(q, autoescape=True),
                              ProjectTitle.keywords.icontains(q, autoescape=True)))
    if year_id:
        stmt = stmt.where(Team.academic_year_id == year_id)
    rows = (await db.execute(stmt)).all()
    ids = [r[0].id for r in rows]
    members = await _members(db, ids)
    finals = {s.team_id: s for s in (await db.execute(
        select(Submission).where(Submission.team_id.in_(ids), Submission.stage == SubmissionStage.FINAL)
        .order_by(Submission.version_no)  # the latest version wins
    )).scalars()}
    result = []
    for team, label, mark, title, advisor in rows:
        final = finals.get(team.id)
        result.append(ArchiveOut(
            team_id=team.id, team_name=team.team_name, year_label=label,
            title=title.title_text if title else None,
            abstract=title.abstract if title else None,
            keywords=title.keywords if title else None,
            advisor_name=advisor, members=members.get(team.id, []),
            total_score=mark.total_score, finalized_at=mark.finalized_at,
            final_url=final.external_url if final else None,
            final_submission_id=final.id if final and final.file_path else None,
        ))
    return result


@router.get("/archive", response_model=list[ArchiveOut])
async def archive(q: str | None = None, year_id: int | None = None, db: AsyncSession = Depends(get_db),
                  user: User = Depends(require_role([UserRole.COORDINATOR, UserRole.ADVISOR]))):
    return await _archive(db, q, year_id)


def _csv(filename: str, header: list[str], rows: list[list]) -> Response:
    def safe(value) -> str:  # stop spreadsheets from running a cell as a formula
        s = "" if value is None else str(value)
        return "'" + s if s.startswith(("=", "+", "-", "@", "\t", "\r")) else s

    out = StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    writer.writerows([[safe(v) for v in row] for row in rows])
    return Response(out.getvalue().encode("utf-8-sig"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/exports/marks.csv")
async def export_marks(status: MarkStatus | None = None, db: AsyncSession = Depends(get_db),
                       actor: User = Depends(coordinator)):
    return _csv("marks.csv",
                ["Team", "Title", "Members", "Advisor", "Internal examiner", "External examiner",
                 "Advisor mark", "Internal mark", "External mark", "Total", "Status"],
                [[r.team_name, r.title, "; ".join(r.members), r.advisor_name, r.internal_examiner,
                  r.external_examiner, r.advisor_score, r.internal_score, r.external_score,
                  r.total_score, r.status] for r in await _mark_rows(db, status=status)])


@router.get("/exports/archive.csv")
async def export_archive(q: str | None = None, year_id: int | None = None,
                         db: AsyncSession = Depends(get_db), actor: User = Depends(coordinator)):
    return _csv("archive.csv",
                ["Year", "Team", "Title", "Abstract", "Keywords", "Advisor", "Members", "Total", "Final link"],
                [[r.year_label, r.team_name, r.title, r.abstract, r.keywords, r.advisor_name,
                  "; ".join(r.members), r.total_score, r.final_url]
                 for r in await _archive(db, q, year_id)])
