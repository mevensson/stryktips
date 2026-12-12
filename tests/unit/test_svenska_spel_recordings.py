import pytest
import requests

from tests.e2e.svenska_spel_recordings import recorded_response


def test_missing_draw_recording_reports_full_url():
    url = "https://api.spela.svenskaspel.se/draw/1/stryktipset/draws/999999999"

    with pytest.raises(AssertionError) as error:
        recorded_response(url)

    assert url in str(error.value)


def test_drawless_month_recording_raises_http_404():
    url = (
        "https://api.spela.svenskaspel.se/draw/1/results/datepicker/"
        "?month=4&product=stryktipset&year=2020"
    )

    response = recorded_response(url)

    with pytest.raises(requests.HTTPError, match="404 Client Error: Not Found"):
        response.raise_for_status()
