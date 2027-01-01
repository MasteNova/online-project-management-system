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
    email = f"a_{uuid.uuid4().hex[:10]}@amu.edu.et"
    _sql(
        "INSERT INTO users (full_name, email, password_hash, role, max_teams, is_active, created_at) "
        "VALUES (%s,%s,%s,%s,6,true,NOW())",
        ("Test User", email, get_password_hash(PW), role),
    )
    return email


def user_count():
    return _sql("SELECT count(*) FROM users", fetch=True)[0][0]


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def login(c, email, password=PW):
    r = c.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text


def year_payload():
    return {
        "label": f"TEST-{uuid.uuid4().hex[:6]}",
        "start_date": "2027-09-01T00:00:00",
        "end_date": "2028-07-01T00:00:00",
    }


def test_01_rbac_student_blocked(client):
    login(client, new_user("STUDENT"))
    assert client.get(f"{API}/users").status_code == 403
    assert client.post(f"{API}/academic-years", json=year_payload()).status_code == 403
    assert client.post(
        f"{API}/users",
        json={"full_name": "X Y", "email": f"x{uuid.uuid4().hex[:6]}@amu.edu.et", "role": "STUDENT"},
    ).status_code == 403


def test_02_year_lifecycle_single_active(client):
    login(client, new_user("COORDINATOR"))
    payload = year_payload()
    r = client.post(f"{API}/academic-years", json=payload)
    assert r.status_code == 201, r.text
    year_id = r.json()["id"]
    assert r.json()["is_active"] is False

    assert client.post(f"{API}/academic-years", json=payload).status_code == 409
    bad = year_payload()
    bad["end_date"] = "2027-01-01T00:00:00"
    assert client.post(f"{API}/academic-years", json=bad).status_code == 422

    r = client.post(f"{API}/academic-years/{year_id}/activate")
    assert r.status_code == 200 and r.json()["is_active"] is True
    assert _sql("SELECT count(*) FROM academic_years WHERE is_active = true", fetch=True)[0][0] == 1

    active = client.get(f"{API}/academic-years/active")
    assert active.status_code == 200 and active.json()["id"] == year_id
    assert client.get(f"{API}/auth/me").json()["active_year"]["id"] == year_id


def test_03_provision_deactivate_reactivate(client):
    login(client, new_user("COORDINATOR"))
    email = f"prov_{uuid.uuid4().hex[:8]}@amu.edu.et"
    r = client.post(f"{API}/users", json={"full_name": "Provisioned Student", "email": email, "role": "STUDENT"})
    assert r.status_code == 201, r.text
    uid = r.json()["user"]["id"]
    temp = r.json()["temp_password"]
    assert temp and len(temp) >= 8

    assert client.post(f"{API}/users", json={"full_name": "Dup", "email": email, "role": "STUDENT"}).status_code == 409

    with TestClient(app) as sc:
        login(sc, email, temp)
        assert sc.get(f"{API}/auth/me").status_code == 200
        assert client.patch(f"{API}/users/{uid}/status", json={"is_active": False}).status_code == 200
        assert sc.get(f"{API}/auth/me").status_code == 401          # session revoked immediately
        assert sc.post(f"{API}/auth/login", json={"email": email, "password": temp}).status_code == 403
        assert client.patch(f"{API}/users/{uid}/status", json={"is_active": True}).status_code == 200
        login(sc, email, temp)


def test_04_reset_password_and_self_guard(client):
    coord = new_user("COORDINATOR")
    login(client, coord)
    me = client.get(f"{API}/auth/me").json()
    assert client.patch(f"{API}/users/{me['id']}/status", json={"is_active": False}).status_code == 409

    student = new_user("STUDENT")
    sid = _sql("SELECT id FROM users WHERE email = %s", (student,), fetch=True)[0][0]
    r = client.post(f"{API}/users/{sid}/reset-password", json={})
    assert r.status_code == 200
    new_pw = r.json()["temp_password"]
    assert client.post(f"{API}/auth/login", json={"email": student, "password": PW}).status_code == 401
    with TestClient(app) as sc:
        login(sc, student, new_pw)


def test_05_csv_import_dry_run_and_commit(client):
    login(client, new_user("COORDINATOR"))
    tag = uuid.uuid4().hex[:6]
    emails = [f"imp{i}_{tag}@amu.edu.et" for i in range(3)]
    csv_text = (
        "full_name,email,role,password,max_teams\n"
        f"Abebe Kebede,{emails[0]},STUDENT,,\n"
        f"Sara Tesfaye,{emails[1]},STUDENT,,\n"
        f"Dr. Alemu Bekele,{emails[2]},ADVISOR,,4\n"
    )
    payload = csv_text.encode("utf-8-sig")

    before = user_count()
    r = client.post(
        f"{API}/users/import?dry_run=true",
        files={"file": ("users.csv", payload, "text/csv")},
    )
    assert r.status_code == 200, r.text
    assert r.json()["created"] == 0 and user_count() == before

    r = client.post(f"{API}/users/import", files={"file": ("users.csv", payload, "text/csv")})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["created"] == 3 and user_count() == before + 3
    advisor = [u for u in body["users"] if u["role"] == "ADVISOR"][0]
    with TestClient(app) as ac:
        login(ac, advisor["email"], advisor["temp_password"])

    # re-import: all-or-nothing rejection
    r = client.post(f"{API}/users/import", files={"file": ("users.csv", payload, "text/csv")})
    assert r.status_code == 422 and user_count() == before + 3


def test_06_csv_bad_rows_rejected(client):
    login(client, new_user("COORDINATOR"))
    tag = uuid.uuid4().hex[:6]
    before = user_count()
    csv_text = (
        "full_name,email,role\n"
        f"Good Person,good_{tag}@amu.edu.et,STUDENT\n"
        f"Bad Role,bad_{tag}@amu.edu.et,EXAMINER\n"
    )
    r = client.post(
        f"{API}/users/import",
        files={"file": ("u.csv", csv_text.encode("utf-8-sig"), "text/csv")},
    )
    assert r.status_code == 422 and user_count() == before  # nothing partially created

    r = client.post(
        f"{API}/users/import",
        files={"file": ("u.csv", b"email,role\nx@amu.edu.et,STUDENT\n", "text/csv")},
    )
    assert r.status_code == 422  # missing full_name column
