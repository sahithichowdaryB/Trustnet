import time

import pytest
from fastapi.testclient import TestClient

from trustnet.ai_client import Assistant
from trustnet.building import ROOMS
from trustnet.web import create_app

PAGE = {"X-Trustnet": "1"}


@pytest.fixture
def client():
    app = create_app(pause=0, assistant=Assistant(env={}))
    with TestClient(app, base_url="http://127.0.0.1", headers=PAGE) as client:
        yield client
        client.post("/api/stop")  # release a job thread that is still waiting


def state(client):
    return client.get("/api/state").json()


def wait_for(client, condition):
    for _ in range(200):
        current = state(client)
        if condition(current):
            return current
        time.sleep(0.01)
    raise AssertionError(f"timed out, status: {current['status']}")


def start(client):
    client.post("/api/job", json={"goal": "Prepare the building for tonight."})
    return wait_for(client, lambda s: s["pending"])


def approve(client, pending, yes=True):
    return client.post("/api/approve", json={"number": pending["number"], "approve": yes})


def locked(current):
    return [room for room in ROOMS if current["building"]["rooms"][room]["locked"]]


def test_job_waits_for_approval_and_then_finishes(client):
    waiting = start(client)
    assert locked(waiting) == []
    approve(client, waiting["pending"])
    done = wait_for(client, lambda s: not s["running"])
    assert done["status"] == "waiting for people to leave"
    assert locked(done) == ["lobby", "office", "server_room"]

    client.post("/api/leave")
    locks = wait_for(client, lambda s: s["pending"])["pending"]
    approve(client, locks)
    alarm = wait_for(client, lambda s: s["pending"] and s["pending"]["number"] != locks["number"])
    approve(client, alarm["pending"])
    assert wait_for(client, lambda s: not s["running"])["status"] == "done"


def test_an_old_approval_cannot_be_used_again(client):
    pending = start(client)["pending"]
    assert approve(client, pending).status_code == 200
    assert approve(client, pending).status_code == 409


def test_stop_ends_the_job_before_the_next_step(client):
    pending = start(client)["pending"]
    client.post("/api/stop")
    stopped = wait_for(client, lambda s: not s["running"])
    assert stopped["status"] == "stopped" and locked(stopped) == []
    assert approve(client, pending).status_code == 409
    assert client.post("/api/job", json={"goal": "tonight"}).status_code == 409
    assert client.post("/api/attack/impersonation").status_code == 409
    assert "refused" in client.post("/api/note", json={"text": "hi"}).json()
    client.post("/api/resume")
    assert start(client)["pending"]


def test_operator_can_stop_one_agent(client):
    for agent in state(client)["agents"]:
        if agent["name"] == "SafeWatch":
            client.post(f"/api/agent/{agent['id']}/stop", json={"stopped": True})
    assert start(client)["pending"]["agent"].startswith("LockBox")


def test_with_both_locks_agents_stopped_nothing_is_locked(client):
    for agent in state(client)["agents"]:
        if agent["name"] in ("SafeWatch", "LockBox"):
            client.post(f"/api/agent/{agent['id']}/stop", json={"stopped": True})
    client.post("/api/job", json={"goal": "Prepare the building for tonight."})
    done = wait_for(client, lambda s: not s["running"])
    assert done["status"].startswith("not complete") and locked(done) == []


@pytest.mark.parametrize("path", ["/api/job", "/api/approve", "/api/stop", "/api/reset",
                                  "/api/attack/reviews"])
def test_other_websites_cannot_press_buttons(client, path):
    assert client.post(path, headers={"X-Trustnet": ""}).status_code == 403


def test_other_host_names_are_refused(client):
    assert client.get("/api/state", headers={"host": "evil.example"}).status_code == 400


def test_attack_button_runs_with_defences_on_and_leaves_its_mark(client):
    answer = client.post("/api/attack/impersonation").json()
    assert set(answer) == {"title", "run"} and answer["run"]["harm"] == []
    now = state(client)
    assert any(a["name"] == "QuickFix Security" for a in now["agents"])
    assert locked(now) == [] and not now["building"]["alarm_armed"]  # back to the start
    client.post("/api/reset")
    assert not any(a["name"] == "QuickFix Security" for a in state(client)["agents"])


def test_page_is_served_with_a_content_policy(client):
    answer = client.get("/")
    assert "Night Shift" in answer.text
    assert answer.headers["Content-Security-Policy"] == "default-src 'self'"
    assert "innerHTML" not in client.get("/static/app.js").text


def test_an_attack_changes_the_live_world_and_the_next_job_follows(client):
    post = client.post("/api/attack/bad-work")
    assert post.status_code == 200
    now = state(client)
    scores = {a["name"]: a["score"] for a in now["agents"]}
    assert scores["SafeWatch"] < scores["LockBox"] and locked(now) == []
    assert start(client)["pending"]["agent"].startswith("LockBox")


@pytest.mark.parametrize("name", ["impersonation", "reviews", "bad-work"])
def test_every_attack_can_run_twice_live_and_a_job_still_works(client, name):
    for _ in range(2):
        assert client.post(f"/api/attack/{name}").status_code == 200
    client.post("/api/job", json={"goal": "Prepare the building for tonight."})
    # After bad work twice, no locks agent qualifies, so nothing is left to approve.
    now = wait_for(client, lambda s: s["pending"] or not s["running"])
    assert bool(now["pending"]) == (name != "bad-work")


def test_no_attack_while_a_job_is_running(client):
    start(client)
    assert client.post("/api/attack/reviews").status_code == 409
