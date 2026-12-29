.PHONY: up down logs migrate migrations superuser test lint fmt check audit sh

up:            ; docker compose up -d --build
down:          ; docker compose down
logs:          ; docker compose logs -f web
migrate:       ; docker compose exec web python manage.py migrate
migrations:    ; docker compose exec web python manage.py makemigrations
superuser:     ; docker compose exec web python manage.py createsuperuser
test:          ; docker compose exec web pytest --cov
lint:          ; docker compose exec web ruff check .
fmt:           ; docker compose exec web ruff format .
check:         ; docker compose exec web python manage.py makemigrations --check --dry-run
audit:         ; docker compose exec web pip-audit
sh:            ; docker compose exec web bash
