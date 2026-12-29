# Contributing — AMU Final-Year Project Management System

## Non-negotiables
1. **No Advisor role.** Ever.
2. Business logic in `apps/<app>/services.py`. Views orchestrate; models hold data.
3. Every invariant gets a database constraint. Service checks are the first line, not the only line.
4. Workflow status changes go through transition services only (Doc 02 §7).
5. Permissions enforced server-side at three levels: role → department/cycle scope → object.
6. Academic records are append-only. Never overwrite a decision, score or version.
7. No secrets in git. `.env` is local only.

## Branching
- `main` is protected and always deployable.
- Feature branches: `feat/<app>-<short-desc>` · fixes: `fix/<...>` · docs: `docs/<...>`
- One vertical slice per PR. Small PRs merge faster.

## Commits — Conventional Commits
```
feat(teams): enforce single active membership per cycle (BR-001)
fix(defense): prevent room double-booking under concurrency (BR-012)
test(evaluation): lock submitted evaluations (AC-011)
chore(ci): add migration drift check
```

## Local setup
```bash
cp .env.example .env
docker compose up -d db
python -m venv .venv && source .venv/bin/activate
pip install -r requirements/dev.txt
python manage.py migrate
pytest
```

## Before opening a PR
```bash
ruff check . && ruff format .
python manage.py makemigrations --check --dry-run
pytest --cov
```

## Definition of Done
Code + migration + constraint + tests (allowed **and** denied paths) + audit entry where sensitive + doc reference.
