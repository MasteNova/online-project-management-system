import zipfile
from io import BytesIO

import pytest

from app.core.config import settings
from tests.test_advisors import API, client, ensure_active_year, login, new_user, team_with_title, uid  # noqa: F401

PDF = b"%PDF-1.7\nhello"


def docx():
    b = BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("word/document.xml", "<w/>")
    return b.getvalue()


@pytest.fixture(scope="module", autouse=True)
def tmp_uploads(tmp_path_factory):
    old = settings.UPLOAD_DIR
    settings.UPLOAD_DIR = str(tmp_path_factory.mktemp("uploads"))
    yield
    settings.UPLOAD_DIR = old


@pytest.fixture(scope="module")
def ctx(client):
    coord, adv, other = new_user("COORDINATOR"), new_user("ADVISOR"), new_user("ADVISOR")
    team, title, student = team_with_title(client)
    login(client, coord)
    assert client.patch(f"{API}/titles/{title}/decision", json={"status": "APPROVED"}).status_code == 200
    return {"coord": coord, "adv": adv, "other": other, "student": student, "team": team}


def send(client, name="a.pdf", data=PDF, stage="PROPOSAL"):
    return client.post(f"{API}/submissions", data={"stage": stage}, files={"file": (name, data)})


def test_01_locked_until_advisor_assigned(client, ctx):
    login(client, ctx["student"])
    assert send(client).status_code == 409
    login(client, ctx["coord"])
    r = client.post(f"{API}/assignments", json={"team_id": ctx["team"], "advisor_id": uid(ctx["adv"])})
    assert r.status_code == 200, r.text


def test_02_upload_validation_and_versions(client, ctx, monkeypatch):
    login(client, ctx["student"])
    assert send(client, "a.exe").status_code == 415
    assert send(client, "a.pdf", b"not a pdf").status_code == 415
    assert send(client, "a.docx", b"PK junk").status_code == 415
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 0)
    assert send(client).status_code == 413
    monkeypatch.undo()
    assert client.post(f"{API}/submissions", data={"stage": "PROPOSAL"}).status_code == 400
    assert client.post(f"{API}/submissions",
                       data={"stage": "PROPOSAL", "external_url": "http://x.com"}).status_code == 400

    first, second = send(client), send(client, "b.docx", docx())
    assert (first.status_code, second.status_code) == (201, 201), second.text
    assert (first.json()["version_no"], second.json()["version_no"]) == (1, 2)
    link = client.post(f"{API}/submissions",
                       data={"stage": "CHAPTER_1", "external_url": "https://example.com/doc"})
    assert link.status_code == 201 and link.json()["version_no"] == 1
    ctx["v1"], ctx["v2"] = first.json()["id"], second.json()["id"]
    assert client.get(f"{API}/submissions/{ctx['v1']}/download").content == PDF


def test_03_only_assigned_advisor_sees_and_reviews(client, ctx):
    body = {"decision": "MINOR_FIX", "comment": "Fix references."}
    login(client, ctx["other"])
    assert client.get(f"{API}/submissions/{ctx['v2']}/download").status_code == 404
    assert client.post(f"{API}/submissions/{ctx['v2']}/feedback", json=body).status_code == 404
    assert client.get(f"{API}/submissions").json() == []
    login(client, ctx["student"])
    assert client.post(f"{API}/submissions/{ctx['v2']}/feedback", json=body).status_code == 403


def test_04_feedback_is_latest_only_and_immutable(client, ctx):
    login(client, ctx["adv"])
    queue = client.get(f"{API}/submissions/review-queue").json()
    assert ctx["v2"] in [s["id"] for s in queue] and ctx["v1"] not in [s["id"] for s in queue]
    url = f"{API}/submissions/{ctx['v2']}/feedback"
    assert client.post(f"{API}/submissions/{ctx['v1']}/feedback",
                       json={"decision": "APPROVED", "comment": "ok"}).status_code == 409
    assert client.post(url, json={"decision": "REWRITE", "comment": "   "}).status_code == 422
    r = client.post(url, json={"decision": "MINOR_FIX", "comment": "Fix references."})
    assert r.status_code == 201 and r.json()["feedback"]["decision"] == "MINOR_FIX"
    assert client.post(url, json={"decision": "APPROVED", "comment": "changed"}).status_code == 409
    assert len(client.get(f"{API}/submissions/review-queue").json()) == 1
