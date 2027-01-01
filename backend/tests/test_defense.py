import random
import uuid
from datetime import datetime, timedelta

import pytest

from tests.test_advisors import API, client, ensure_active_year, login, new_user, team_with_title, uid  # noqa: F401

# A random far-off slot, so bookings left by earlier runs never clash.
SLOT = datetime(2100, 1, 1, 9) + timedelta(days=random.randrange(100000))
NAMES = [f"Examiner {uuid.uuid4().hex[:8]}" for _ in range(4)]
SCORES = {"advisor_score": 35, "internal_score": 25.5, "external_score": 20}


@pytest.fixture(scope="module")
def ctx(client):
    coord = new_user("COORDINATOR")
    teams = []
    for _ in range(2):
        adv = new_user("ADVISOR")
        team, title, student = team_with_title(client)
        login(client, coord)
        assert client.patch(f"{API}/titles/{title}/decision", json={"status": "APPROVED"}).status_code == 200
        assert client.post(f"{API}/assignments", json={"team_id": team, "advisor_id": uid(adv)}).status_code == 200
        teams.append((team, student))
    return {"coord": coord, "teams": teams}


def book(client, team, room, a, b, minutes=0):
    return client.put(f"{API}/defenses/{team}", json={
        "start_time": (SLOT + timedelta(minutes=minutes)).isoformat(), "room": room,
        "internal_examiner": a, "external_examiner": b})


def save(client, *teams, **change):
    return client.put(f"{API}/marks/bulk", json={"rows": [{"team_id": t, **SCORES, **change} for t in teams]})


def test_01_scheduling_and_clashes(client, ctx):
    (t1, _), (t2, _) = ctx["teams"]
    a, b, c, d = NAMES
    login(client, ctx["coord"])
    assert save(client, t1).status_code == 409
    assert book(client, t1, "R1", a, a).status_code == 400
    assert book(client, t1, "R1", a, b).status_code == 200
    assert book(client, t2, "r1", c, d, 30).status_code == 409  # same room
    assert book(client, t2, "R2", a.upper(), d, 30).status_code == 409  # same person
    assert book(client, t2, "R1", c, d, 60).status_code == 200  # back to back


def test_02_marks_lock_archive_and_export(client, ctx):
    (t1, student), (t2, _) = ctx["teams"]
    login(client, ctx["coord"])
    assert save(client, t1, advisor_score=41).status_code == 422
    assert save(client, t1, 999999999).status_code == 404
    r = save(client, t1, total_score=100)
    assert r.status_code == 200 and r.json()[0]["total_score"] == 80.5
    login(client, student)
    assert client.get(f"{API}/marks/{t1}").status_code == 404
    assert client.get(f"{API}/defenses").json()[0]["total_score"] is None
    assert client.get(f"{API}/archive").status_code == 403

    login(client, ctx["coord"])
    finalize = f"{API}/marks/finalize"
    assert client.post(finalize, json={"team_ids": [t1]}).status_code == 400
    assert client.post(finalize, json={"team_ids": [t1, t2], "confirm": True}).status_code == 409
    assert client.post(finalize, json={"team_ids": [t1], "confirm": True}).status_code == 200
    assert save(client, t1).status_code == 409
    item = next(x for x in client.get(f"{API}/archive").json() if x["team_id"] == t1)
    assert item["abstract"] and item["keywords"] == "iot, farms"
    for name in ("marks", "archive"):
        assert client.get(f"{API}/exports/{name}.csv").content.startswith(b"\xef\xbb\xbf")
    login(client, student)
    assert client.get(f"{API}/marks/{t1}").json()["total_score"] == 80.5
