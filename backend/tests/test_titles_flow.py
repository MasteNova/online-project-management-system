import uuid
import psycopg
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.core.security import get_password_hash

DSN = settings.DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")
PW = "password123"
API = "/api/v1"


def _sql(query, params=(), fetch=False):
    with psycopg.connect(DSN) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall() if fetch else None
        conn.commit()
    return rows


def new_user(role="STUDENT"):
    email = f"t_{uuid.uuid4().hex[:10]}@amu.edu.et"
    _sql(
        "INSERT INTO users (full_name, email, password_hash, role, max_teams, is_active, created_at) "
        "VALUES (%s,%s,%s,%s,6,true,NOW())",
        ("Test User", email, get_password_hash(PW), role),
    )
    return email


@pytest.fixture(scope="module", autouse=True)
def ensure_active_year():
    if not _sql("SELECT id FROM academic_years WHERE is_active = true LIMIT 1", fetch=True):
        _sql(
            "INSERT INTO academic_years (label, start_date, end_date, is_active) "
            "VALUES (%s, NOW(), NOW() + INTERVAL '300 days', true)",
            (f"TEST-{uuid.uuid4().hex[:6]}",),
        )


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def login(client, email):
    r = client.post(f"{API}/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text


def test_01_similarity_requires_auth(client):
    client.cookies.clear()
    r = client.get(f"{API}/titles/similar", params={"q": "coffee leaf disease"})
    assert r.status_code == 401


def test_02_team_and_title_lifecycle(client):
    student = new_user()
    coordinator = new_user("COORDINATOR")
    login(client, student)

    team_name = f"Team-{uuid.uuid4().hex[:8]}"
    r = client.post(f"{API}/teams", json={"team_name": team_name})
    assert r.status_code == 201, r.text
    assert len(r.json()["members"]) == 1

    # one active team per student per year
    assert client.post(f"{API}/teams", json={"team_name": team_name + "X"}).status_code == 409
    assert client.get(f"{API}/teams/mine").status_code == 200

    title_a = f"Smart Irrigation Control System {uuid.uuid4().hex[:6]}"
    r = client.post(f"{API}/titles", json={
        "title_text": title_a,
        "abstract": "This project automates irrigation scheduling for smallholder farms.",
        "keywords": "iot, irrigation",
    })
    assert r.status_code == 201, r.text
    a_id = r.json()["id"]
    assert r.json()["status"] == "PENDING"

    title_b = f"Campus Clinic Booking Portal {uuid.uuid4().hex[:6]}"
    r = client.post(f"{API}/titles", json={
        "title_text": title_b,
        "abstract": "A web portal for booking campus clinic appointments online.",
        "keywords": "web, clinic",
    })
    assert r.status_code == 201, r.text
    b_id = r.json()["id"]

    # similarity finds the just-submitted title
    r = client.get(f"{API}/titles/similar", params={"q": title_a})
    assert r.status_code == 200
    assert r.json()[0]["similarity_pct"] >= 90

    # RBAC: student cannot decide
    assert client.patch(f"{API}/titles/{a_id}/decision",
                        json={"status": "APPROVED"}).status_code == 403

    login(client, coordinator)
    q = client.get(f"{API}/titles/queue", params={"status_filter": "PENDING"})
    assert q.status_code == 200 and a_id in [t["id"] for t in q.json()]

    # non-approved decision requires a comment
    assert client.patch(f"{API}/titles/{a_id}/decision",
                        json={"status": "NEEDS_EDIT"}).status_code == 422
    assert client.patch(f"{API}/titles/{a_id}/decision",
                        json={"status": "NEEDS_EDIT", "decision_note": "Narrow the scope."}).status_code == 200

    # approve A, then B must be blocked
    r = client.patch(f"{API}/titles/{a_id}/decision", json={"status": "APPROVED"})
    assert r.status_code == 200 and r.json()["decided_by"] is not None
    assert client.patch(f"{API}/titles/{b_id}/decision", json={"status": "APPROVED"}).status_code == 409

    # student cannot submit another title once approved
    login(client, student)
    r = client.post(f"{API}/titles", json={
        "title_text": f"Another Different Title {uuid.uuid4().hex[:6]}",
        "abstract": "Attempting a second submission after approval has happened.",
        "keywords": "test",
    })
    assert r.status_code == 409


def test_03_abstract_word_limit(client):
    login(client, new_user())
    r = client.post(f"{API}/titles", json={
        "title_text": "A Very Long Abstract Test Title",
        "abstract": "word " * 251,
        "keywords": "test",
    })
    assert r.status_code == 422


def test_04_team_member_cap(client):
    login(client, new_user())
    r = client.post(f"{API}/teams", json={
        "team_name": f"Big-{uuid.uuid4().hex[:8]}",
        "member_emails": [f"x{i}@amu.edu.et" for i in range(5)],
    })
    assert r.status_code == 422  # creator + 5 > 5


def test_05_member_cannot_be_in_two_teams(client):
    s1, s2, s3 = new_user(), new_user(), new_user()
    login(client, s1)
    assert client.post(f"{API}/teams", json={
        "team_name": f"T1-{uuid.uuid4().hex[:8]}", "member_emails": [s2]}).status_code == 201
    login(client, s3)
    assert client.post(f"{API}/teams", json={
        "team_name": f"T2-{uuid.uuid4().hex[:8]}", "member_emails": [s2]}).status_code == 409
