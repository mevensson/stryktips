import pytest
import requests

from tests.e2e.svenska_spel_recordings import recorded_response

BASE_URL = "https://api.spela.svenskaspel.se"
DRAW_PATH = "/draw/1/stryktipset/draws/"
DATEPICKER_PATH = "/draw/1/results/datepicker/"


@pytest.mark.parametrize(
    "path",
    [
        pytest.param(f"{DRAW_PATH}000999999999", id="draw"),
        pytest.param(
            f"{DATEPICKER_PATH}?month=01&product=stryktipset&year=0001",
            id="datepicker",
        ),
    ],
)
def test_missing_recording_reports_full_url(path):
    url = BASE_URL + path

    with pytest.raises(AssertionError) as error:
        recorded_response(url)

    assert str(error.value) == f"No Svenska Spel recording for {url}"


@pytest.mark.parametrize(
    ("path", "canonical_path"),
    [
        pytest.param(f"{DRAW_PATH}004900", f"{DRAW_PATH}4900", id="draw"),
        pytest.param(
            f"{DATEPICKER_PATH}?month=005&product=stryktipset&year=002025",
            f"{DATEPICKER_PATH}?product=stryktipset&year=2025&month=5",
            id="datepicker",
        ),
    ],
)
def test_recording_normalizes_supported_urls(path, canonical_path):
    url = BASE_URL + path
    expected = recorded_response(BASE_URL + canonical_path)

    response = recorded_response(url)

    assert (response.url, response.status_code, response.json()) == (
        url,
        expected.status_code,
        expected.json(),
    )


@pytest.mark.parametrize(
    "url",
    [
        pytest.param("https://[", id="malformed"),
        pytest.param(
            f"http://api.spela.svenskaspel.se{DRAW_PATH}4900", id="wrong-scheme"
        ),
        pytest.param(f"https://example.org{DRAW_PATH}4900", id="wrong-host"),
        pytest.param(f"{BASE_URL}{DRAW_PATH}4900#", id="draw-fragment"),
        pytest.param(f"{BASE_URL}{DRAW_PATH}4900?", id="draw-query"),
        pytest.param(f"{BASE_URL}{DRAW_PATH}000", id="zero-draw"),
        pytest.param(
            f"{BASE_URL}{DATEPICKER_PATH}?product=stryktipset&year=2025&year=2025&month=5",
            id="duplicate-parameter",
        ),
        pytest.param(
            f"{BASE_URL}{DATEPICKER_PATH}?product=stryktipset&year=2025&month=13",
            id="invalid-month",
        ),
    ],
)
def test_unsupported_recording_url_reports_full_url(url):
    with pytest.raises(AssertionError) as error:
        recorded_response(url)

    assert str(error.value) == f"Unsupported Svenska Spel URL: {url}"


def test_drawless_month_recording_raises_http_404():
    url = (
        "https://api.spela.svenskaspel.se/draw/1/results/datepicker/"
        "?month=4&product=stryktipset&year=2020"
    )

    response = recorded_response(url)

    with pytest.raises(requests.HTTPError, match="404 Client Error: Not Found"):
        response.raise_for_status()
