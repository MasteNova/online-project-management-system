# AMU Advisor-less Final-Year Project Management System

University academic platform managing the full final-year project lifecycle:
academic setup → enrollment → teams → proposals → milestones → submissions →
defense → evaluation → revisions → final verification → archive → reports.

**Roles:** Administrator · Coordinator · Examiner · Student. **No Advisor role.**

## Stack
Python 3.12 · Django 5.2 LTS · PostgreSQL 16 · Django Templates · Docker · GitHub Actions

## Quick start
```bash
cp .env.example .env
docker compose up -d --build
docker compose exec web python manage.py migrate
docker compose exec web python manage.py createsuperuser
open http://localhost:8000/healthz/
```

## Development
```bash
make test     # pytest + coverage
make lint     # ruff
make check    # migration drift check
```

## Documentation
| Doc | Title | Status |
|---|---|---|
| 01 | PRD / SRS v1.0 | Approved baseline |
| 02 | Database Design Specification v2.0 | Approved |
| 03 | UI/UX Specification | Pending |

## Rules
Business logic in services. Invariants in database constraints. Academic records
are append-only. Permissions enforced server-side. See `CONTRIBUTING.md`.

## Security
Never commit `.env`, credentials or real student data. Report vulnerabilities
privately to the maintainers, not via public issues.
