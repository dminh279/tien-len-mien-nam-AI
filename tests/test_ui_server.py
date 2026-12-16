"""Start the real server on a free port and talk to it over HTTP."""

import json
import threading
import urllib.error
import urllib.request

import pytest

from ui.server import make_server

POSITION = {
    "my_hand": "4S 4H 7D 9C JS JH KD 2C".split(),
    "played": "3S 3C 3D 3H 5S 5C 6D 6H 8S 8C 10D 10H JC QH QS QC AS AD 2S 2D".split(),
    "opponent_card_counts": [9, 7, 8],
    "eligible_opponents": [True, True, True],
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
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_serves_the_page_and_its_assets(base_url):
    status, content_type, body = get(base_url + "/")
    assert status == 200
    assert content_type.startswith("text/html")
    assert "Tiến Lên" in body
    assert get(base_url + "/app.js")[1].startswith("text/javascript")
    assert get(base_url + "/style.css")[1].startswith("text/css")


@pytest.mark.parametrize("path", ["/missing", "/../pyproject.toml", "/static/app.js", "/ui/server.py"])
def test_only_the_three_page_files_are_served(base_url, path):
    with pytest.raises(urllib.error.HTTPError) as error:
        get(base_url + path)
    assert error.value.code == 404


def test_analyse_endpoint_returns_exact_probabilities(base_url):
    status, data = post(base_url + "/api/analyse", json.dumps(POSITION).encode("utf-8"))
    assert status == 200
    assert data["ok"] is True
    pairs = [move["probability"] for move in data["moves"] if move["kind"] == "pair"]
    assert pairs == ["11651881/11685817", "1046/1265"]


def test_invalid_positions_are_reported_not_crashed_on(base_url):
    status, data = post(base_url + "/api/analyse", json.dumps({**POSITION, "opponent_card_counts": [1, 1, 1]}).encode())
    assert status == 200
    assert data["ok"] is False and "inconsistent" in data["error"]


@pytest.mark.parametrize("body", [b"not json", b""])
def test_malformed_requests_get_400(base_url, body):
    status, data = post(base_url + "/api/analyse", body)
    assert status == 400
    assert data["ok"] is False


def test_other_post_paths_get_404(base_url):
    status, _ = post(base_url + "/api/other", b"{}")
    assert status == 404
