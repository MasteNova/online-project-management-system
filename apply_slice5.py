"""Run once from the OPMS folder: backend\\venv\\Scripts\\python.exe apply_slice5.py

Edits existing files, writes the migration, creates .env and .gitignore.
Checks everything first and changes nothing if a check fails. Safe to run twice.
"""
import os
import re
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACK = ROOT / "backend"
planned: dict[Path, str] = {}


def load(p: Path) -> str:
    return planned.get(p) or p.read_text(encoding="utf-8-sig")


def edit(rel: str, done_marker: str, pattern: str, replacement: str) -> None:
    p = BACK / rel
    s = load(p)
    if done_marker in s:
        return
    new, n = re.subn(pattern, replacement, s, count=1, flags=re.S)
    if n != 1:
        sys.exit(f"STOP: could not find the expected code in {rel}. Nothing was changed. Send me that file.")
    planned[p] = new


main = load(BACK / "app/main.py")
if "advisors_router" not in main or "AdvisorAssignmentHistory" not in load(BACK / "app/models.py"):
    sys.exit("STOP: Slice 4 is not in your code yet. Nothing was changed. Finish Slice 4 first.")

# Bug fix 1: the 'one active year' index was on id, so it enforced nothing.
edit("app/models.py", "'uq_one_active_academic_year', 'is_active'",
     r"'uq_one_active_academic_year',\s*'id'", "'uq_one_active_academic_year', 'is_active'")
# One feedback per submission, enforced by the database.
edit("app/models.py", "uq_feedback_submission",
     r'(__tablename__ = "feedback"\n)',
     r"""\1    __table_args__ = (UniqueConstraint('submission_id', name='uq_feedback_submission'),)\n""")
# Bug fix 2: anyone could call seed-test-user and create a coordinator.
edit("app/core/config.py", "ENABLE_DEV_ENDPOINTS",
     r"(\n    ALGORITHM)", r"\n    ENABLE_DEV_ENDPOINTS: bool = False\1")
edit("app/modules/auth/router.py", "ENABLE_DEV_ENDPOINTS",
     r"(async def seed_test_user\([^\n]*\n)",
     r"\1    if not settings.ENABLE_DEV_ENDPOINTS:\n        raise HTTPException(status.HTTP_404_NOT_FOUND)\n")
if "submissions_router" not in main:
    planned[BACK / "app/main.py"] = main.rstrip() + (
        "\n\nfrom app.modules.submissions.router import router as submissions_router\n"
        "app.include_router(submissions_router, prefix=settings.API_V1_STR)\n")

for path, text in planned.items():
    path.write_text(text, encoding="utf-8")
    print("updated", path.relative_to(ROOT))

versions = BACK / "migrations" / "versions"
if not any("uq_feedback_submission" in f.read_text(encoding="utf-8") for f in versions.glob("*.py")):
    from alembic import command
    from alembic.config import Config

    os.chdir(BACK)
    sys.path.insert(0, str(BACK))
    cfg = Config(str(BACK / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACK / "migrations"))
    script = command.revision(cfg, message="submissions feedback and active year fix")
    body = '''def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_one_active_academic_year")
    op.execute("""UPDATE academic_years SET is_active = false WHERE is_active
        AND id <> (SELECT max(id) FROM academic_years WHERE is_active)""")
    op.create_index('uq_one_active_academic_year', 'academic_years', ['is_active'],
                    unique=True, postgresql_where=sa.text('is_active = true'))
    op.create_unique_constraint('uq_feedback_submission', 'feedback', ['submission_id'])


def downgrade() -> None:
    op.drop_constraint('uq_feedback_submission', 'feedback', type_='unique')
'''
    p = Path(script.path)
    head = p.read_text(encoding="utf-8").split("def upgrade()")[0]
    p.write_text(head + body, encoding="utf-8")
    print("created migration", p.name)

env = BACK / ".env"
if not env.exists():
    env.write_text(f"SECRET_KEY={secrets.token_hex(32)}\nENABLE_DEV_ENDPOINTS=true\n", encoding="utf-8")
    print("created backend/.env (never commit this file)")

ignore = ROOT / ".gitignore"
have = ignore.read_text(encoding="utf-8-sig").splitlines() if ignore.exists() else []
add = [x for x in ["venv/", ".env", "__pycache__/", "*.pyc", ".pytest_cache/", "uploads/", "node_modules/"] if x not in have]
if add:
    ignore.write_text("\n".join(have + add) + "\n", encoding="utf-8")
    print("updated .gitignore")
print("DONE")
