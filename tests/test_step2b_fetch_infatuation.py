"""step2b_fetch_infatuation.py must not record "the site did not answer" as
"The Infatuation has no review".

A cached {"not_found": true} is never fetched again, so writing it for a
dropped connection or a block loses that restaurant's rating for good, with
nothing on the page to show it. A 429 or 5xx was already left uncached; a
timeout, a dropped connection and a 403 were not.

No test here touches the network: `requests.get` and `time.sleep` are replaced.
"""
import json

import pytest
import requests

import scripts.step2b_fetch_infatuation as step2b

NOT_REVIEWED = {"rating": None, "not_found": True}
REVIEW = '<h1>Kalaya</h1><div data-testid="ratingBadge-rating">8.7</div>'


class Response:
    def __init__(self, status_code, text=""):
        self.status_code = status_code
        self.text = text
        self.url = "https://example.test/review"


@pytest.fixture
def run(monkeypatch, tmp_path):
    """Run main() over `names`; `answer(url)` returns a Response or raises."""
    restaurants, cache = tmp_path / "restaurants.json", tmp_path / "cache.json"
    monkeypatch.setattr(step2b, "RESTAURANTS_PATH", str(restaurants))
    monkeypatch.setattr(step2b, "CACHE_PATH", str(cache))
    monkeypatch.setattr(step2b.time, "sleep", lambda seconds: None)

    def _run(names, answer):
        calls = []

        def get(url, **kwargs):
            calls.append(url)
            return answer(url)

        monkeypatch.setattr(step2b.requests, "get", get)
        restaurants.write_text(json.dumps([{"name": n} for n in names]))
        try:
            step2b.main()
            stopped = False
        except SystemExit as e:
            assert e.code, "stopping early must not look like success"
            stopped = True
        return (json.loads(cache.read_text()) if cache.exists() else {}), calls, stopped

    return _run


@pytest.mark.parametrize("error", [
    requests.ConnectTimeout, requests.ReadTimeout, requests.ConnectionError,
])
def test_a_network_error_is_not_cached_as_not_reviewed(run, error):
    def answer(url):
        raise error("no answer")

    cache, _, _ = run(["Kalaya"], answer)
    assert cache == {}


@pytest.mark.parametrize("status", [401, 403, 429, 500, 503])
def test_a_refusal_is_not_cached_as_not_reviewed(run, status):
    cache, _, _ = run(["Kalaya"], lambda url: Response(status))
    assert cache == {}


@pytest.mark.parametrize("status", [404, 410])
def test_a_missing_review_is_still_cached(run, status):
    cache, _, stopped = run(["Kalaya"], lambda url: Response(status))
    assert cache == {"Kalaya": NOT_REVIEWED}
    assert not stopped


def test_the_next_run_picks_up_what_the_last_one_could_not_ask(run):
    run(["Kalaya"], lambda url: Response(403))
    cache, _, _ = run(["Kalaya"], lambda url: Response(200, REVIEW))
    assert cache["Kalaya"]["rating"] == 8.7


def test_a_run_stops_when_the_site_keeps_not_answering(run):
    names = [f"Place {i}" for i in range(20)]
    cache, calls, stopped = run(names, lambda url: Response(403))
    assert stopped
    assert len(calls) == step2b.MAX_CONSECUTIVE_FAILURES
    assert cache == {}


def test_scattered_failures_do_not_stop_the_run(run):
    names = [f"Place {i}" for i in range(20)]

    def answer(url):
        # Every even-numbered place is refused; the odd ones have no review.
        number = int(url.split("place-")[1].split("-")[0])
        return Response(403 if number % 2 == 0 else 404)

    cache, _, stopped = run(names, answer)
    assert not stopped
    assert sorted(cache) == sorted(n for n in names if int(n.split()[1]) % 2)
