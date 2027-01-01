import uuid
import psycopg
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.core.security import get_password_hash

DSN = settings.DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")
API = "/api/v1"
PW = "password123"


def _sql(query, params=(), fetch=False):
    with psycopg.connect(DSN) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall() if fetch else None
        conn.commit()
    return rows


def new_user(role="STUDENT"):
    email = f"v_{uuid.uuid4().hex[:10]}@amu.edu.et"
    _sql(
        "INSERT INTO users (full_name, email, password_hash, role, max_teams, is_active, created_at) "
        "VALUES (%s,%s,%s,%s,6,true,NOW())",
        ("Test User", email, get_password_hash(PW), role),
    )
    return email


def uid(email):
    return _sql("SELECT id FROM users WHERE email = %s", (email,), fetch=True)[0][0]


def login(c, email):
    r = c.post(f"{API}/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text


def team_with_title(client):
    """Fresh student -> team -> PENDING title. Returns (team_id, title_id, student_email)."""
    student = new_user()
    login(client, student)
    r = client.post(f"{API}/teams", json={"team_name": f"AT-{uuid.uuid4().hex[:8]}"})
    assert r.status_code == 201, r.text
    team_id = r.json()["id"]
    r = client.post(f"{API}/titles", json={
        "title_text": f"Irrigation Automation {uuid.uuid4().hex[:6]}",
        "abstract": "Automated scheduling and monitoring for smallholder farms.",
        "keywords": "iot, farms",
    })
    assert r.status_code == 201, r.text
    return team_id, r.json()["id"], student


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


@pytest.fixture(scope="module")
def ctx(client):
    coord, adv1, adv2 = new_user("COORDINATOR"), new_user("ADVISOR"), new_user("ADVISOR")
    team1, title1, s1 = team_with_title(client)
    team2, title2, s2 = team_with_title(client)
    login(client, coord)
    for tid in (title1, title2):
        r = client.patch(f"{API}/titles/{tid}/decision", json={"status": "APPROVED"})
        assert r.status_code == 200, r.text
    return {
        "coord": coord, "adv1": adv1, "adv2": adv2, "s1": s1,
        "adv1_id": uid(adv1), "adv2_id": uid(adv2), "s1_id": uid(s1),
        "team1": team1, "title1": title1, "team2": team2,
    }


def test_01_rbac(client, ctx):
    login(client, ctx["s1"])
    assert client.get(f"{API}/advisors/workload").status_code == 403
    assert client.post(
        f"{API}/assignments",
        json={"team_id": ctx["team1"], "advisor_id": ctx["adv1_id"]},
    ).status_code == 403
    assert client.patch(
        f"{API}/advisors/{ctx['adv1_id']}/capacity",
        json={"max_teams": 3},
    ).status_code == 403
    assert client.get(f"{API}/assignments/my-teams").status_code == 403
    login(client, ctx["adv1"])
    assert client.get(f"{API}/advisors/workload").status_code == 403


def test_02_workload_and_capacity(client, ctx):
    login(client, ctx["coord"])
    rows = client.get(f"{API}/advisors/workload").json()
    row = next(r for r in rows if r["id"] == ctx["adv1_id"])
    assert row["assigned_count"] == 0 and row["max_teams"] == 6 and row["remaining"] == 6

    r = client.patch(f"{API}/advisors/{ctx['adv1_id']}/capacity", json={"max_teams": 1})
    assert r.status_code == 200 and r.json()["max_teams"] == 1
    assert client.patch(f"{API}/advisors/{ctx['adv1_id']}/capacity", json={"max_teams": 0}).status_code == 422
    assert client.patch(f"{API}/advisors/{ctx['s1_id']}/capacity", json={"max_teams": 3}).status_code == 404


def test_03_assignment_rules(client, ctx):
    login(client, ctx["coord"])
    # unknown team / non-advisor user
    assert client.post(
        f"{API}/assignments",
        json={"team_id": 99999999, "advisor_id": ctx["adv1_id"]},
    ).status_code == 404
    assert client.post(
        f"{API}/assignments",
        json={"team_id": ctx["team1"], "advisor_id": ctx["s1_id"]},
    ).status_code == 400

    # team with only a PENDING title cannot be assigned (FR-ADV-03)
    pending_team, _, _ = team_with_title(client)
    login(client, ctx["coord"])
    assert client.post(
        f"{API}/assignments",
        json={"team_id": pending_team, "advisor_id": ctx["adv1_id"]},
    ).status_code == 409

    # first assignment: capacity 1, count 0 -> no warning
    r = client.post(f"{API}/assignments", json={"team_id": ctx["team1"], "advisor_id": ctx["adv1_id"]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["assigned_count"] == 1 and body["capacity_warning"] is False
    assert body["previous_advisor_id"] is None

    # duplicate assignment blocked
    assert client.post(
        f"{API}/assignments",
        json={"team_id": ctx["team1"], "advisor_id": ctx["adv1_id"]},
    ).status_code == 409

    # second assignment: count 1 >= max 1 -> warning, still 200
    r = client.post(f"{API}/assignments", json={"team_id": ctx["team2"], "advisor_id": ctx["adv1_id"]})
    assert r.status_code == 200 and r.json()["capacity_warning"] is True

    # deactivated advisor rejected (UC-03)
    adv3 = new_user("ADVISOR")
    adv3_id = uid(adv3)
    assert client.patch(f"{API}/users/{adv3_id}/status", json={"is_active": False}).status_code == 200
    assert client.post(
        f"{API}/assignments",
        json={"team_id": ctx["team2"], "advisor_id": adv3_id},
    ).status_code == 400


def test_04_reassignment_and_audit(client, ctx):
    login(client, ctx["coord"])
    r = client.post(f"{API}/assignments", json={
        "team_id": ctx["team1"], "advisor_id": ctx["adv2_id"], "note": "Load balancing",
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["previous_advisor_id"] == ctx["adv1_id"] and body["note"] == "Load balancing"

    rows = {r["id"]: r for r in client.get(f"{API}/advisors/workload").json()}
    assert rows[ctx["adv1_id"]]["assigned_count"] == 1   # only team2 remains
    assert rows[ctx["adv2_id"]]["assigned_count"] == 1

    hist = client.get(f"{API}/assignments/history", params={"team_id": ctx["team1"]}).json()
    assert len(hist) == 2
    assert hist[0]["new_advisor_id"] == ctx["adv2_id"] and hist[0]["old_advisor_id"] == ctx["adv1_id"]
    assert hist[0]["actor_name"] == "Test User" and hist[0]["created_at"]
    assert hist[1]["old_advisor_id"] is None and hist[1]["new_advisor_id"] == ctx["adv1_id"]

    # FR-ADV-03: title untouched by reassignment
    title_status = _sql("SELECT status FROM project_titles WHERE id = %s", (ctx["title1"],), fetch=True)[0][0]
    assert title_status == "APPROVED"


def test_05_advisor_my_teams(client, ctx):
    login(client, ctx["adv2"])
    mine = client.get(f"{API}/assignments/my-teams").json()
    assert [t["team_id"] for t in mine] == [ctx["team1"]]
    assert mine[0]["approved_title"] and mine[0]["member_count"] == 1

    login(client, ctx["adv1"])
    assert [t["team_id"] for t in client.get(f"{API}/assignments/my-teams").json()] == [ctx["team2"]]


def test_06_assignable_listing(client, ctx):
    pending_team, _, _ = team_with_title(client)
    login(client, ctx["coord"])
    rows = {t["team_id"]: t for t in client.get(f"{API}/assignments/teams").json()}
    assert rows[ctx["team1"]]["eligible"] is True
    assert rows[ctx["team1"]]["advisor_id"] == ctx["adv2_id"]
    assert rows[pending_team]["eligible"] is False
    assert rows[pending_team]["approved_title"] is None
