import pytest

from tests.e2e.svenska_spel_recordings import recorded_response


def test_missing_draw_recording_reports_full_url():
    url = "https://api.spela.svenskaspel.se/draw/1/stryktipset/draws/999999999"

    with pytest.raises(AssertionError) as error:
        recorded_response(url)

    assert url in str(error.value)
