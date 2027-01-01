"""Run once from the OPMS folder. Changes nothing if a check fails. Safe to run twice."""
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent / "backend" / "app"
planned: dict[Path, str] = {}


def load(rel: str) -> str:
    p = APP / rel
    return planned.get(p) or p.read_text(encoding="utf-8-sig")


def edit(rel: str, marker: str, pattern: str, replacement: str) -> None:
    s = load(rel)
    if marker in s:
        return
    new, n = re.subn(pattern, replacement, s, count=1)
    if n != 1:
        sys.exit(f"STOP: expected code not found in {rel}. Nothing was changed. Send me that file.")
    planned[APP / rel] = new


edit("core/config.py", "DEFENSE_MINUTES", r"(\n    ALGORITHM)",
     r"\n    DEFENSE_MINUTES: int = 60\n    MARK_MAX_ADVISOR: float = 40\n"
     r"    MARK_MAX_INTERNAL: float = 30\n    MARK_MAX_EXTERNAL: float = 30\1")

# A finalized project accepts no new uploads and no advisor change.
LOCK = ("if (await db.execute(select(Mark.id).where(Mark.team_id == team.id, "
        "Mark.status == MarkStatus.FINALIZED))).first():\n"
        "        raise HTTPException(409, \"Marks are finalized. This project is locked.\")\n\n    ")
for rel, anchor in (("modules/submissions/router.py", "latest = (await db.execute("),
                    ("modules/advisors/router.py", "approved = (await db.execute(")):
    s = load(rel)
    if "MarkStatus" not in s:
        s, n = re.subn(re.escape(anchor), lambda m: LOCK + anchor, s, count=1)
        if n != 1:
            sys.exit(f"STOP: expected code not found in {rel}. Nothing was changed.")
        s, n = re.subn(r"\nrouter = APIRouter", "\nfrom app.models import Mark, MarkStatus\n\nrouter = APIRouter", s, count=1)
        if n != 1:
            sys.exit(f"STOP: expected code not found in {rel}. Nothing was changed.")
        planned[APP / rel] = s

main = load("main.py")
if "defense_router" not in main:
    planned[APP / "main.py"] = main.rstrip() + (
        "\n\nfrom app.modules.defense.router import router as defense_router\n"
        "app.include_router(defense_router, prefix=settings.API_V1_STR)\n")

for path, text in planned.items():
    path.write_text(text, encoding="utf-8")
    print("updated", path.name, "in", path.parent.name)
print("DONE")
