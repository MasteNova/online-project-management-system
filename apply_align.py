"""Run once from the OPMS folder, after Slice 6. Safe to run twice."""
import os
import re
import sys
from pathlib import Path

BACK = Path(__file__).resolve().parent / "backend"
planned: dict[Path, str] = {}


def edit(rel: str, marker: str, pattern: str, replacement: str, count: int = 1) -> None:
    p = BACK / rel
    s = planned.get(p) or p.read_text(encoding="utf-8-sig")
    if marker in s:
        return
    new, n = re.subn(pattern, replacement, s, count=count)
    if n != count:
        sys.exit(f"STOP: expected code not found in {rel}. Nothing was changed. Send me that file.")
    planned[p] = new


config = (BACK / "app/core/config.py").read_text(encoding="utf-8-sig")
if "MARK_MAX_ADVISOR" not in config:
    sys.exit("STOP: apply Slice 6 first. Nothing was changed.")

# Examiners are recorded by name: they have no portal accounts (PRD section 3, FR-MARK-01).
for column in ("internal_examiner", "external_examiner"):
    edit("app/models.py", f"{column}: Mapped[Optional[str]]",
         rf"{column}: Mapped\[Optional\[int\]\][^\n]*",
         f"{column}: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)")
# API contract: PATCH for feedback (POST still works).
edit("app/modules/submissions/router.py", '@router.patch("/{submission_id}/feedback"',
     r'(@router\.post\("/\{submission_id\}/feedback"[^\n]*\n)',
     r'@router.patch("/{submission_id}/feedback", response_model=SubmissionOut)\n\1')
# Section 14: Secure cookie flag in production.
edit("app/core/config.py", "COOKIE_SECURE", r"(\n    ALGORITHM)", r"\n    COOKIE_SECURE: bool = False\1")
edit("app/modules/auth/router.py", "COOKIE_SECURE", r"secure=False,", "secure=settings.COOKIE_SECURE,")

for path, new in planned.items():
    path.write_text(new, encoding="utf-8")
    print("updated", path.name)

versions = BACK / "migrations" / "versions"
if not any("examiner names" in f.read_text(encoding="utf-8") for f in versions.glob("*.py")):
    from alembic import command
    from alembic.config import Config

    os.chdir(BACK)
    sys.path.insert(0, str(BACK))
    cfg = Config(str(BACK / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACK / "migrations"))
    script = Path(command.revision(cfg, message="examiner names").path)
    body = '''def upgrade() -> None:
    for col in ("internal_examiner", "external_examiner"):
        op.execute(f"ALTER TABLE defenses DROP CONSTRAINT IF EXISTS defenses_{col}_fkey")
        op.execute(f"ALTER TABLE defenses ALTER COLUMN {col} TYPE varchar(100) USING {col}::text")
        op.execute(f"UPDATE defenses d SET {col} = u.full_name FROM users u WHERE d.{col} = u.id::text")


def downgrade() -> None:
    raise NotImplementedError("Examiner names cannot be turned back into account ids.")
'''
    head = script.read_text(encoding="utf-8").split("def upgrade()")[0]
    script.write_text(head + body, encoding="utf-8")
    print("created migration", script.name)
print("DONE")
