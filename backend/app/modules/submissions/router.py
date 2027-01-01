"""FR-SUB: versioned submissions and structured advisor feedback.

Append-only: there are no update or delete endpoints here.
"""
import os
import zipfile
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_db
from app.core.deps import get_current_user, require_role
from app.models import (
    AcademicYear, Feedback, Submission, SubmissionStage, Team, TeamMember, User, UserRole,
)
from app.schemas.submissions import FeedbackIn, FeedbackOut, SubmissionOut

from app.models import Mark, MarkStatus

router = APIRouter(prefix="/submissions", tags=["Submissions & Feedback"])


async def _active_year(db: AsyncSession) -> AcademicYear:
    year = (await db.execute(
        select(AcademicYear).where(AcademicYear.is_active.is_(True)).limit(1)
    )).scalar_one_or_none()
    if not year:
        raise HTTPException(status.HTTP_409_CONFLICT, "No active academic year.")
    return year


async def _is_member(db: AsyncSession, team_id: int, user_id: int) -> bool:
    return (await db.execute(
        select(TeamMember.id).where(TeamMember.team_id == team_id, TeamMember.student_id == user_id)
    )).first() is not None


async def _visible_submission(db: AsyncSession, submission_id: int, user: User):
    """Return (submission, team) or 404, so outsiders cannot probe which ids exist."""
    row = (await db.execute(
        select(Submission, Team).join(Team, Team.id == Submission.team_id)
        .where(Submission.id == submission_id)
    )).first()
    if row:
        sub, team = row
        if (user.role == UserRole.COORDINATOR
                or (user.role == UserRole.ADVISOR and team.advisor_id == user.id)
                or (user.role == UserRole.STUDENT and await _is_member(db, team.id, user.id))):
            return sub, team
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Submission not found.")


async def _out(db: AsyncSession, subs: list[Submission]) -> list[SubmissionOut]:
    if not subs:
        return []
    feedback = {f.submission_id: f for f in (await db.execute(
        select(Feedback).where(Feedback.submission_id.in_([s.id for s in subs]))
    )).scalars()}
    user_ids = {s.uploaded_by for s in subs} | {f.advisor_id for f in feedback.values()}
    names = dict((await db.execute(
        select(User.id, User.full_name).where(User.id.in_(user_ids))
    )).all())
    teams = dict((await db.execute(
        select(Team.id, Team.team_name).where(Team.id.in_({s.team_id for s in subs}))
    )).all())
    result = []
    for s in subs:
        f = feedback.get(s.id)
        result.append(SubmissionOut(
            id=s.id, team_id=s.team_id, team_name=teams[s.team_id], stage=s.stage,
            version_no=s.version_no, has_file=s.file_path is not None,
            external_url=s.external_url, uploaded_by_name=names[s.uploaded_by],
            created_at=s.created_at,
            feedback=FeedbackOut(decision=f.decision, comment=f.comment,
                                 advisor_name=names[f.advisor_id], created_at=f.created_at) if f else None,
        ))
    return result


async def _read_checked(file: UploadFile) -> tuple[bytes, str]:
    """Enforce the size limit, then check the content matches the extension."""
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File exceeds {settings.MAX_UPLOAD_MB} MB.")
    ext = Path(file.filename or "").suffix.lower()
    if ext == ".pdf" and data.startswith(b"%PDF-"):
        return data, "pdf"
    if ext == ".docx" and data.startswith(b"PK"):
        try:
            with zipfile.ZipFile(BytesIO(data)) as z:
                if "word/document.xml" in z.namelist():
                    return data, "docx"
        except zipfile.BadZipFile:
            pass
    raise HTTPException(415, "Only real PDF or DOCX files are accepted.")


@router.post("", response_model=SubmissionOut, status_code=201)
async def upload(
    stage: SubmissionStage = Form(...),
    file: UploadFile | None = File(default=None),
    external_url: str | None = Form(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role([UserRole.STUDENT])),
):
    url = (external_url or "").strip() or None
    if (file is None) == (url is None):
        raise HTTPException(400, "Send exactly one of: file or external_url.")
    if url:
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.netloc or len(url) > 500:
            raise HTTPException(400, "external_url must be an HTTPS link of at most 500 characters.")
    data, ext = await _read_checked(file) if file else (None, None)

    year = await _active_year(db)
    # Row lock on the team: two uploads at once cannot get the same version number.
    team = (await db.execute(
        select(Team).join(TeamMember, TeamMember.team_id == Team.id)
        .where(Team.academic_year_id == year.id, TeamMember.student_id == user.id)
        .with_for_update(of=Team)
    )).scalar_one_or_none()
    if not team:
        raise HTTPException(404, "You are not in a team for the active academic year.")
    if team.advisor_id is None:
        raise HTTPException(409, "Uploads unlock after an advisor is assigned to your team (UC-03).")

    if (await db.execute(select(Mark.id).where(Mark.team_id == team.id, Mark.status == MarkStatus.FINALIZED))).first():
        raise HTTPException(409, "Marks are finalized. This project is locked.")

    latest = (await db.execute(
        select(func.max(Submission.version_no))
        .where(Submission.team_id == team.id, Submission.stage == stage)
    )).scalar()
    version = (latest or 0) + 1

    path = None
    if data is not None:
        # Built only from ids and enums: nothing the user typed reaches the path.
        relative = Path(f"year_{year.id}") / f"team_{team.id}" / stage.value / f"v{version}.{ext}"
        path = Path(settings.UPLOAD_DIR) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        tmp.write_bytes(data)
        os.replace(tmp, path)

    sub = Submission(
        team_id=team.id, stage=stage, version_no=version,
        file_path=relative.as_posix() if path else None,
        external_url=url, uploaded_by=user.id,
    )
    db.add(sub)
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        if path:
            path.unlink(missing_ok=True)
        raise
    return (await _out(db, [sub]))[0]


@router.get("", response_model=list[SubmissionOut])
async def list_submissions(
    team_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Students see their team, advisors their assigned teams, the coordinator everything."""
    year = await _active_year(db)
    stmt = (select(Submission).join(Team, Team.id == Submission.team_id)
            .where(Team.academic_year_id == year.id))
    if user.role == UserRole.ADVISOR:
        stmt = stmt.where(Team.advisor_id == user.id)
    elif user.role == UserRole.STUDENT:
        stmt = stmt.where(Team.id.in_(select(TeamMember.team_id).where(TeamMember.student_id == user.id)))
    if team_id is not None:
        stmt = stmt.where(Team.id == team_id)
    stmt = stmt.order_by(Submission.created_at.desc(), Submission.id.desc())
    return await _out(db, list((await db.execute(stmt)).scalars()))


@router.get("/review-queue", response_model=list[SubmissionOut])
async def review_queue(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role([UserRole.ADVISOR])),
):
    """Latest version of each team and stage that has no feedback yet, oldest first."""
    year = await _active_year(db)
    latest = (select(Submission.team_id, Submission.stage, func.max(Submission.version_no).label("v"))
              .group_by(Submission.team_id, Submission.stage).subquery())
    stmt = (
        select(Submission)
        .join(latest, (latest.c.team_id == Submission.team_id)
              & (latest.c.stage == Submission.stage) & (latest.c.v == Submission.version_no))
        .join(Team, Team.id == Submission.team_id)
        .outerjoin(Feedback, Feedback.submission_id == Submission.id)
        .where(Team.academic_year_id == year.id, Team.advisor_id == user.id, Feedback.id.is_(None))
        .order_by(Submission.created_at, Submission.id)
    )
    return await _out(db, list((await db.execute(stmt)).scalars()))


@router.get("/{submission_id}/download")
async def download(
    submission_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    sub, team = await _visible_submission(db, submission_id, user)
    if not sub.file_path:
        raise HTTPException(404, "This submission is a link, not a file.")
    path = Path(settings.UPLOAD_DIR) / sub.file_path
    if not path.is_file():
        raise HTTPException(404, "File is missing on the server.")
    return FileResponse(path, filename=f"team{team.id}_{sub.stage.value}_v{sub.version_no}{path.suffix}")


@router.patch("/{submission_id}/feedback", response_model=SubmissionOut)
@router.post("/{submission_id}/feedback", response_model=SubmissionOut, status_code=201)
async def give_feedback(
    submission_id: int,
    payload: FeedbackIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role([UserRole.ADVISOR])),
):
    sub, team = await _visible_submission(db, submission_id, user)
    # Same lock as upload, so a new version cannot slip in while we review.
    await db.execute(select(Team.id).where(Team.id == team.id).with_for_update())
    latest = (await db.execute(
        select(func.max(Submission.version_no))
        .where(Submission.team_id == sub.team_id, Submission.stage == sub.stage)
    )).scalar()
    if sub.version_no != latest:
        raise HTTPException(409, f"A newer version (v{latest}) exists. Review that one.")
    if (await db.execute(select(Feedback.id).where(Feedback.submission_id == sub.id))).first():
        raise HTTPException(409, "Feedback was already given and cannot be changed.")
    db.add(Feedback(submission_id=sub.id, advisor_id=user.id,
                    decision=payload.decision, comment=payload.comment))
    await db.commit()
    return (await _out(db, [sub]))[0]
