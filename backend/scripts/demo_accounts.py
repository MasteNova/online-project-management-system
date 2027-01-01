"""DEV ONLY. Creates demo accounts and one ready-to-use team. Safe to run again."""
from datetime import datetime, timedelta

from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_password_hash
from app.models import AcademicYear, ProjectTitle, Team, TeamMember, TitleStatus, User, UserRole

PASSWORD = "Demo@12345"
ACCOUNTS = [
    ("coordinator@amu.edu.et", "Demo Coordinator", UserRole.COORDINATOR),
    ("advisor@amu.edu.et", "Dr. Demo Advisor", UserRole.ADVISOR),
    ("student1@amu.edu.et", "Demo Student One", UserRole.STUDENT),
    ("student2@amu.edu.et", "Demo Student Two", UserRole.STUDENT),
]


def main() -> None:
    if not settings.ENABLE_DEV_ENDPOINTS:
        raise SystemExit("Refused: set ENABLE_DEV_ENDPOINTS=true in backend/.env (development only).")
    with Session(create_engine(settings.DATABASE_URL)) as db:
        users = {}
        for email, name, role in ACCOUNTS:
            user = db.scalar(select(User).where(User.email == email))
            if not user:
                user = User(email=email, full_name=name, role=role)
                db.add(user)
            user.password_hash, user.is_active = get_password_hash(PASSWORD), True
            users[email] = user

        db.execute(update(AcademicYear).values(is_active=False))
        year = db.scalar(select(AcademicYear).where(AcademicYear.label == "DEMO"))
        if not year:
            year = AcademicYear(label="DEMO", start_date=datetime.now(),
                                end_date=datetime.now() + timedelta(days=300))
            db.add(year)
        year.is_active = True
        db.flush()

        student = users["student1@amu.edu.et"]
        in_team = db.scalar(select(Team.id).join(TeamMember, TeamMember.team_id == Team.id)
                            .where(Team.academic_year_id == year.id, TeamMember.student_id == student.id))
        if not in_team:
            team = Team(team_name="Demo Team", academic_year_id=year.id,
                        advisor_id=users["advisor@amu.edu.et"].id)
            db.add(team)
            db.flush()
            db.add(TeamMember(team_id=team.id, student_id=student.id))
            db.add(ProjectTitle(team_id=team.id, title_text="Smart Irrigation Monitoring for Arba Minch Farms",
                                abstract="A demo project used to try the system.", keywords="iot, farming",
                                status=TitleStatus.APPROVED))
        db.commit()
    for email, _, role in ACCOUNTS:
        print(f"{role.value:12} {email:26} {PASSWORD}")


if __name__ == "__main__":
    main()
