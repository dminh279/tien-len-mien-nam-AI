"""Start the real server on a free port and talk to it over HTTP."""

import json
import threading
import urllib.error
import urllib.request

import pytest

from ui.server import make_server

SETUP = {
    "hand": "3C 4S 5C 6D 7H 8S 9C 9D 10D JH QS KC 2H".split(),
    "names": ["Lan", "Minh", "Tuan"],
    "clockwise": True,
    "three_spades_rule": True,
    "first_play_3s": False,
    "starter": 2,
}


@pytest.fixture(scope="module")
def base_url():
    server = make_server(port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def get(url):
    with urllib.request.urlopen(url, timeout=10) as response:
        return response.status, response.headers["Content-Type"], response.read().decode("utf-8")


def post(url, body):
    data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_serves_the_page_and_its_assets(base_url):
    status, content_type, body = get(base_url + "/")
    assert status == 200 and content_type.startswith("text/html") and "Tiến Lên" in body
    assert get(base_url + "/app.js")[1].startswith("text/javascript")
    assert get(base_url + "/style.css")[1].startswith("text/css")


@pytest.mark.parametrize("path", ["/missing", "/../pyproject.toml", "/static/app.js", "/ui/server.py"])
def test_only_the_three_page_files_are_served(base_url, path):
    with pytest.raises(urllib.error.HTTPError) as error:
        get(base_url + path)
    assert error.value.code == 404


def test_a_game_through_the_api(base_url):
    status, started = post(base_url + "/api/new-game", SETUP)
    assert status == 200 and started["ok"] and started["view"]["current"] == 2
    status, played = post(base_url + "/api/game", {"game": started["game"], "action": {"type": "play", "player": 2, "cards": ["3S"]}})
    assert played["ok"] and played["view"]["current"] == 3
    status, report = post(base_url + "/api/report", {"game": played["game"], "move": ["9C", "9D"]})
    assert report["ok"] and len(report["report"]["opponents"]) == 3


def test_rejected_actions_are_reported_not_crashed_on(base_url):
    _, started = post(base_url + "/api/new-game", SETUP)
    status, result = post(base_url + "/api/game", {"game": started["game"], "action": {"type": "pass", "player": 1}})
    assert status == 200 and result["ok"] is False and "turn" in result["error"]


@pytest.mark.parametrize("body", [b"not json", b""])
def test_malformed_requests_get_400(base_url, body):
    status, data = post(base_url + "/api/game", body)
    assert status == 400 and data["ok"] is False


def test_unknown_api_paths_get_404(base_url):
    status, _ = post(base_url + "/api/analyse", b"{}")
    assert status == 404
