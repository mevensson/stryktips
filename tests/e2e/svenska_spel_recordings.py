import json
import re
from http import HTTPStatus
from io import BytesIO
from pathlib import Path
from urllib.parse import SplitResult, parse_qsl, urlsplit

import requests


def recorded_response(url: str) -> requests.Response:
    status_code, body = _read_recording(_recording_stem(url), url)
    response = requests.Response()
    response.url = url
    response.status_code = status_code
    response.reason = HTTPStatus(status_code).phrase
    response.headers["Content-Type"] = "application/json;charset=utf-8"
    response.encoding = "utf-8"
    response.raw = BytesIO(body)
    return response


def _read_recording(stem: str, url: str) -> tuple[int, bytes]:
    fixtures = Path(__file__).resolve().parent.parent / "fixtures"
    try:
        try:
            recording = json.loads((fixtures / f"{stem}.response.json").read_bytes())
        except FileNotFoundError:
            return 200, (fixtures / f"{stem}.json").read_bytes()
    except FileNotFoundError as error:
        raise AssertionError(f"No Svenska Spel recording for {url}") from error
    return int(recording["status_code"]), json.dumps(
        recording["body"], ensure_ascii=False
    ).encode("utf-8")


def _recording_stem(url: str) -> str:
    parts = _validate_svenska_spel_url(url)

    draw = re.fullmatch(r"/draw/1/stryktipset/draws/([0-9]+)(/result)?", parts.path)
    if draw and "?" not in url and draw[1].strip("0"):
        prefix = "result" if draw[2] else "draw"
        return f"{prefix}_{draw[1].lstrip('0')}"

    if parts.path == "/draw/1/results/datepicker/":
        stem = _datepicker_stem(parts.query)
        if stem:
            return stem

    raise AssertionError(f"Unsupported Svenska Spel URL: {url}")


def _validate_svenska_spel_url(url: str) -> SplitResult:
    try:
        parts = urlsplit(url)
    except ValueError as error:
        raise AssertionError(f"Unsupported Svenska Spel URL: {url}") from error
    if (
        parts.scheme != "https"
        or parts.netloc != "api.spela.svenskaspel.se"
        or "#" in url
    ):
        raise AssertionError(f"Unsupported Svenska Spel URL: {url}")

    return parts


def _datepicker_stem(query_string: str) -> str | None:
    try:
        query = parse_qsl(query_string, keep_blank_values=True, strict_parsing=True)
    except ValueError:
        return None
    params = dict(query)
    if (
        len(query) == 3
        and set(params) == {"product", "year", "month"}
        and params["product"] == "stryktipset"
        and re.fullmatch(r"[0-9]+", params["year"])
        and re.fullmatch(r"[0-9]+", params["month"])
    ):
        month = params["month"].lstrip("0") or "0"
        if month in {str(number) for number in range(1, 13)}:
            year = params["year"].lstrip("0") or "0"
            return f"datepicker_{year}_{month.zfill(2)}"
    return None
