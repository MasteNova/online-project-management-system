## What & why
<!-- Link the requirement: FR-xx / BR-xxx / AC-xxx -->
Closes #

## Requirement traceability
| Type | IDs |
|---|---|
| Functional req | FR- |
| Business rule | BR- |
| Acceptance criteria | AC- |

## Type of change
- [ ] Feature  - [ ] Fix  - [ ] Migration  - [ ] Refactor  - [ ] Docs  - [ ] CI

## Checklist
- [ ] Business logic lives in `services.py`, not views/model.save()
- [ ] Permission checks enforced server-side (role → scope → object)
- [ ] Workflow status changed only via a transition service
- [ ] DB constraint added for any new invariant
- [ ] Sensitive action writes `audit_logs`
- [ ] Tests cover the happy path **and** the forbidden path
- [ ] `ruff check .` and `pytest` pass locally
- [ ] No secrets, no `.env`, no real student data committed
- [ ] Migration is backward-compatible / reversible

## Migrations
<!-- List new migrations and any destructive operation -->

## Screenshots (UI changes)
