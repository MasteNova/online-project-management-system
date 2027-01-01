import asyncio
import sys
from datetime import datetime
from sqlalchemy import select

from app.core.db import AsyncSessionLocal
from app.core.security import get_password_hash
from app.models import (
    AcademicYear, User, UserRole, Team, TeamMember, ProjectTitle, TitleStatus,
)

OLD_TITLES = [
    "AI-Based Coffee Leaf Disease Detection System",
    "Web-Based Student Records Management System for Arba Minch University",
    "IoT Smart Irrigation Control for Banana Farms",
    "Amharic Text Summarization Using Natural Language Processing",
    "Online Campus Lost-and-Found Portal",
]
NEW_TITLES = [
    "Deep Learning Approach for Coffee Bean Quality Grading",
    "Mobile Application for Campus Clinic Appointment Booking",
    "Blockchain-Based Certificate Verification System",
]


async def main():
    async with AsyncSessionLocal() as db:
        async def get_year(label, start, end, active):
            y = (await db.execute(select(AcademicYear).where(AcademicYear.label == label))).scalar_one_or_none()
            if not y:
                y = AcademicYear(label=label, start_date=start, end_date=end, is_active=active)
                db.add(y)
                await db.flush()
            return y

        async def get_user(email, name, role):
            u = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
            if not u:
                u = User(full_name=name, email=email, password_hash=get_password_hash("password123"), role=role)
                db.add(u)
                await db.flush()
            return u

        async def get_team(name, year_id, student_id):
            t = (await db.execute(select(Team).where(Team.team_name == name, Team.academic_year_id == year_id))).scalar_one_or_none()
            if not t:
                t = Team(team_name=name, academic_year_id=year_id)
                db.add(t)
                await db.flush()
                db.add(TeamMember(team_id=t.id, student_id=student_id))
            return t

        async def add_titles(team_id, texts, status):
            for text in texts:
                exists = (await db.execute(select(ProjectTitle).where(
                    ProjectTitle.team_id == team_id, ProjectTitle.title_text == text
                ))).scalar_one_or_none()
                if not exists:
                    db.add(ProjectTitle(
                        team_id=team_id,
                        title_text=text,
                        abstract="Sample abstract for similarity testing.",
                        keywords="sample, test",
                        status=status,
                        decided_at=datetime(2026, 6, 1) if status == TitleStatus.APPROVED else None,
                    ))

        from sqlalchemy import update
        await db.execute(update(AcademicYear).values(is_active=False))
        await db.flush()
        old = await get_year("2018 E.C.", datetime(2025, 9, 1), datetime(2026, 7, 1), False)
        new = await get_year("2019 E.C.", datetime(2026, 9, 1), datetime(2027, 7, 1), True)
        new.is_active = True

        s1 = await get_user("student1@amu.edu.et", "Abebe Kebede", UserRole.STUDENT)
        s2 = await get_user("student2@amu.edu.et", "Sara Tesfaye", UserRole.STUDENT)
        await get_user("advisor1@amu.edu.et", "Dr. Alemu Bekele", UserRole.ADVISOR)

        for idx, text in enumerate(OLD_TITLES, start=1):
            t_old = await get_team(f"Team Legacy {idx}", old.id, s2.id)
            await add_titles(t_old.id, [text], TitleStatus.APPROVED)
        t_new = await get_team("Team Alpha", new.id, s1.id)
        await add_titles(t_new.id, NEW_TITLES, TitleStatus.PENDING)

        await db.commit()
        print("SEED OK: 2 years, 3 users, 2 teams, 8 titles")
        print("Login: student1@amu.edu.et / password123")


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
