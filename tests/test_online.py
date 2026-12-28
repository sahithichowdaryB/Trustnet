"""Going online: a password, separate worlds, and a limit on paid AI questions."""

import httpx
import httpx2
import pytest
from fastapi.testclient import TestClient

from trustnet.ai_client import Assistant
from trustnet.visitors import LOCAL_HOSTS, Settings, Visitors
from trustnet.web import COOKIE, create_app

PASSWORD = "judges-only-2026"
SITE = "trustnet.example.cs.amazonlightsail.com"
ONLINE = Settings("0.0.0.0", 8000, ("*.cs.amazonlightsail.com",), PASSWORD)
PAGE = {"X-Trustnet": "1"}


@pytest.fixture
def app():
    return create_app(pause=0, settings=ONLINE)


def browser(app, password=PASSWORD, host=SITE):
    client = TestClient(app, base_url=f"https://{host}", headers=PAGE)
    if password is not None:
        client.auth = httpx2.BasicAuth("judge", password)
    return client


@pytest.mark.parametrize("password", [None, "", "wrong-password-1", PASSWORD + "x", "é" * 12])
def test_nothing_is_shown_without_the_password(app, password):
    visitor = browser(app, password)
    for path in ("/", "/static/app.js", "/api/state"):
        assert visitor.get(path).status_code == 401
    assert visitor.post("/api/job", json={"goal": "tonight"}).status_code == 401


@pytest.mark.parametrize("header", ["Basic", "Basic !!!", "Bearer abc", "Basic " + "A" * 5])
def test_a_broken_login_header_is_refused(app, header):
    answer = browser(app, None).get("/", headers={"Authorization": header})
    assert answer.status_code == 401


def test_the_right_password_opens_the_page_with_a_safe_cookie(app):
    answer = browser(app).get("/")
    assert answer.status_code == 200 and "Night Shift" in answer.text
    cookie = answer.headers["set-cookie"].lower()
    assert all(word in cookie for word in ("httponly", "secure", "samesite=strict"))


def test_health_needs_no_password_and_other_host_names_are_refused(app):
    assert browser(app, None, "10.0.0.7").get("/health").text == "ok"
    assert browser(app, host="evil.example").get("/").status_code == 400


def test_two_visitors_do_not_disturb_each_other(app):
    one, two = browser(app), browser(app)
    one.get("/"), two.get("/")
    one.post("/api/attack/bad-work")
    one.post("/api/stop")

    def look(visitor):
        state = visitor.get("/api/state").json()
        return state["halted"], {a["name"]: a["score"] for a in state["agents"]}["SafeWatch"]

    assert look(one) == (True, 57.1)
    assert look(two) == (False, 70)
    one.post("/api/reset")
    assert look(one) == (False, 70)


def test_a_made_up_visitor_number_is_not_accepted(app):
    visitor = browser(app)
    visitor.cookies.set(COOKIE, "chosen-by-attacker")
    assert "chosen-by-attacker" not in visitor.get("/").headers["set-cookie"]


def test_all_visitors_together_share_one_ai_limit(tmp_path):
    asked = []

    def answer(request):
        asked.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"text": "ok"}'}}]})

    env = {"OPENROUTER_API_KEY": "test-key-123", "OPENROUTER_MODEL": "test/model"}
    ai = Assistant(env, httpx.MockTransport(answer), tmp_path / "none.json", limit=2)
    app = create_app(pause=0, assistant=ai, settings=ONLINE)
    one, two = browser(app), browser(app)
    assert one.get("/api/state").json()["mode"].startswith("live AI")
    assert [ai.explain("why?")[1] for _ in range(4)] == ["live AI"] * 2 + ["offline rules"] * 2
    assert len(asked) == 2
    for visitor in (one, two):
        assert visitor.get("/api/state").json()["mode"] == "offline rules (not AI)"


def test_online_always_has_an_ai_limit_and_local_use_has_none():
    online = {"TRUSTNET_PASSWORD": PASSWORD}
    assert Settings.read({}).ai_limit is None
    assert Settings.read(online).ai_limit == 300
    assert Settings.read({**online, "TRUSTNET_AI_LIMIT": "0"}).ai_limit == 0
    with pytest.raises(ValueError, match="negative"):
        Settings.read({**online, "TRUSTNET_AI_LIMIT": "-1"})


def test_the_oldest_unused_world_is_stopped_to_make_room():
    class World:
        stopped = False

        def stop(self):
            self.stopped = True

    visitors = Visitors(World, limit=2)
    (a, first), (b, second) = visitors.find(None), visitors.find(None)
    visitors.find(a)  # a was used last, so b makes room
    visitors.find(None)
    assert second.stopped and not first.stopped
    assert visitors.find(a)[1] is first and visitors.find(b)[0] != b


def test_settings_stay_local_unless_a_good_password_is_set():
    assert Settings.read({}) == Settings("127.0.0.1", 8000, LOCAL_HOSTS, "")
    for env in ({"TRUSTNET_HOST": "0.0.0.0"},
                {"TRUSTNET_HOST": "0.0.0.0", "TRUSTNET_PASSWORD": "short"}):
        with pytest.raises(ValueError, match="TRUSTNET_PASSWORD"):
            Settings.read(env)
    assert Settings.read({"TRUSTNET_HOST": "0.0.0.0", "TRUSTNET_PASSWORD": PASSWORD}).online
