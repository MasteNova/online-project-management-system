# backend/app/models.py
import enum
from datetime import datetime
from typing import Optional
from sqlalchemy import String, Boolean, DateTime, ForeignKey, Enum, Text, Float, UniqueConstraint, Index, Integer, text, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.db import Base

# --- ENUMS ---
class UserRole(str, enum.Enum):
    STUDENT = "STUDENT"
    ADVISOR = "ADVISOR"
    COORDINATOR = "COORDINATOR"

class TitleStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    NEEDS_EDIT = "NEEDS_EDIT"
    REJECTED = "REJECTED"

class SubmissionStage(str, enum.Enum):
    PROPOSAL = "PROPOSAL"
    CH1 = "CHAPTER_1"
    CH2 = "CHAPTER_2"
    CH3 = "CHAPTER_3"
    CH4 = "CHAPTER_4"
    CH5 = "CHAPTER_5"
    FINAL = "FINAL_REPORT"

class FeedbackDecision(str, enum.Enum):
    APPROVED = "APPROVED"
    MINOR_FIX = "MINOR_FIX"
    REWRITE = "REWRITE"

class MarkStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    FINALIZED = "FINALIZED"

# --- MODELS ---
class AcademicYear(Base):
    __tablename__ = "academic_years"
    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(50), unique=True)
    start_date: Mapped[datetime] = mapped_column(DateTime)
    end_date: Mapped[datetime] = mapped_column(DateTime)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (
        CheckConstraint('end_date > start_date', name='ck_academic_year_dates'),
        # FR-AUTH-04: exactly one active cohort year, enforced by the database
        Index('uq_one_active_academic_year', 'is_active', unique=True,
              postgresql_where=text('is_active = true')),
    )

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole))
    max_teams: Mapped[int] = mapped_column(Integer, default=6)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Team(Base):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(primary_key=True)
    team_name: Mapped[str] = mapped_column(String(100))
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("academic_years.id"))
    advisor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (UniqueConstraint('team_name', 'academic_year_id', name='uq_team_name_year'),)

class TeamMember(Base):
    __tablename__ = "team_members"
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    joined_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (UniqueConstraint('student_id', 'team_id', name='uq_student_team'),)

class ProjectTitle(Base):
    __tablename__ = "project_titles"
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    title_text: Mapped[str] = mapped_column(String(255))
    abstract: Mapped[str] = mapped_column(Text)
    keywords: Mapped[str] = mapped_column(String(255))
    status: Mapped[TitleStatus] = mapped_column(Enum(TitleStatus), default=TitleStatus.PENDING)
    decision_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    decided_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # GIN Trigram Index for pg_trgm similarity search (FR-TITLE-03)
    __table_args__ = (
        Index('idx_title_trgm', 'title_text', postgresql_using='gin', postgresql_ops={'title_text': 'gin_trgm_ops'}),
        # FR-TITLE-04: at most one APPROVED title per team, enforced by the database
        Index('uq_one_approved_title_per_team', 'team_id', unique=True,
              postgresql_where=text("status = 'APPROVED'")),
    )

class Submission(Base):
    __tablename__ = "submissions"
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    stage: Mapped[SubmissionStage] = mapped_column(Enum(SubmissionStage))
    version_no: Mapped[int] = mapped_column(Integer)
    file_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    external_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (UniqueConstraint('team_id', 'stage', 'version_no', name='uq_team_stage_version'),)

class Feedback(Base):
    __tablename__ = "feedback"
    __table_args__ = (UniqueConstraint('submission_id', name='uq_feedback_submission'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id"))
    advisor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    decision: Mapped[FeedbackDecision] = mapped_column(Enum(FeedbackDecision))
    comment: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    # Immutable append-only by design (FR-SUB-04): no update endpoints for this table.

class Defense(Base):
    __tablename__ = "defenses"
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), unique=True)
    defense_date: Mapped[datetime] = mapped_column(DateTime)
    start_time: Mapped[datetime] = mapped_column(DateTime)
    room: Mapped[str] = mapped_column(String(50))
    internal_examiner: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    external_examiner: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

class Mark(Base):
    __tablename__ = "marks"
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), unique=True)
    advisor_score: Mapped[float] = mapped_column(Float, default=0.0)
    internal_score: Mapped[float] = mapped_column(Float, default=0.0)
    external_score: Mapped[float] = mapped_column(Float, default=0.0)
    total_score: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[MarkStatus] = mapped_column(Enum(MarkStatus), default=MarkStatus.DRAFT)
    finalized_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    finalized_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class AdvisorAssignmentHistory(Base):
    __tablename__ = "advisor_assignment_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    old_advisor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    new_advisor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    # NFR-REL-01: append-only audit. No update/delete endpoints for this table.