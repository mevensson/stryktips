import pytest
import requests

from tests.e2e.svenska_spel_recordings import recorded_response


@pytest.fixture
def svenska_spel(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Replay recorded Svenska Spel responses and expose URLs in request order."""
    requested_urls: list[str] = []

    def get(url: str, *, timeout: int) -> requests.Response:
        assert timeout == 30, f"Unexpected timeout for {url}: {timeout}"
        requested_urls.append(url)
        return recorded_response(url)

    monkeypatch.setattr(requests, "get", get)
    return requested_urls
