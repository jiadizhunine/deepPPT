"""Optional OCR providers. No provider is called implicitly."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .capabilities import baidu_ocr_configuration

TOKEN_URL = "https://aip.baidubce.com/oauth/2.0/token"
BAIDU_ENDPOINTS = {
    "general_basic": "https://aip.baidubce.com/rest/2.0/ocr/v1/general_basic",
    "general": "https://aip.baidubce.com/rest/2.0/ocr/v1/general",
}
MAX_FORM_BYTES = 4 * 1024 * 1024
MAX_IMAGE_BYTES = (MAX_FORM_BYTES * 3 // 4) - 16 * 1024
BAIDU_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp"}


class OcrError(RuntimeError):
    pass


def recognize_image(
    image: str | Path,
    *,
    provider: str = "auto",
    endpoint: str = "general_basic",
    language_type: str = "CHN_ENG",
    timeout: float = 30.0,
    env: dict[str, str] | None = None,
) -> dict:
    """Run OCR only after the caller explicitly invokes this function."""

    if env is None:
        env = os.environ
    if not 0 < timeout <= 120:
        raise OcrError("OCR timeout must be between 0 and 120 seconds")
    if provider == "auto":
        provider = "baidu" if baidu_ocr_configuration(env)["configured"] else "none"
    if provider == "none":
        raise OcrError(
            "no OCR provider is configured. Use host vision, or configure Baidu OCR "
            "and explicitly request provider='baidu'."
        )
    if provider != "baidu":
        raise OcrError(f"unsupported OCR provider: {provider!r}")
    return _recognize_with_baidu(
        Path(image), endpoint=endpoint, language_type=language_type, timeout=timeout, env=env
    )


def _recognize_with_baidu(
    image: Path,
    *,
    endpoint: str,
    language_type: str,
    timeout: float,
    env: dict[str, str],
) -> dict:
    image = image.expanduser().resolve()
    if not image.is_file() or image.suffix.casefold() not in BAIDU_IMAGE_SUFFIXES:
        raise OcrError(f"invalid OCR image: {image}")
    if image.stat().st_size > MAX_IMAGE_BYTES:
        raise OcrError(
            "Baidu OCR image exceeds the conservative pre-encoding size limit; "
            "resize or split the image first."
        )
    if endpoint not in BAIDU_ENDPOINTS:
        raise OcrError(f"unsupported Baidu OCR endpoint: {endpoint!r}")

    token = env.get("BAIDU_OCR_ACCESS_TOKEN") or _fetch_baidu_access_token(env, timeout)
    encoded = base64.b64encode(image.read_bytes()).decode("ascii")
    body = urlencode(
        {
            "image": encoded,
            "language_type": language_type,
            "detect_direction": "true",
            "paragraph": "true",
            "probability": "true",
        }
    ).encode("ascii")
    if len(body) > MAX_FORM_BYTES:
        raise OcrError(
            "Baidu OCR request exceeds the conservative 4 MiB encoded request limit; "
            "resize or split the image first."
        )
    request = Request(
        f"{BAIDU_ENDPOINTS[endpoint]}?access_token={token}",
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    response = _request_json(request, timeout)
    if response.get("error_code"):
        raise OcrError(
            f"Baidu OCR failed with error_code={response.get('error_code')}: "
            f"{response.get('error_msg', 'unknown error')}"
        )
    lines = response.get("words_result") or []
    if not isinstance(lines, list):
        lines = []
    return {
        "provider": "baidu",
        "endpoint": endpoint,
        "request_id": response.get("log_id"),
        "line_count": len(lines),
        "text": "\n".join(
            item.get("words", "") for item in lines if isinstance(item, dict)
        ),
        "lines": lines,
    }


def _fetch_baidu_access_token(env: dict[str, str], timeout: float) -> str:
    api_key = env.get("BAIDU_OCR_API_KEY")
    secret_key = env.get("BAIDU_OCR_SECRET_KEY")
    if not api_key or not secret_key:
        raise OcrError(
            "Baidu OCR is opt-in. Set BAIDU_OCR_ACCESS_TOKEN, or both "
            "BAIDU_OCR_API_KEY and BAIDU_OCR_SECRET_KEY."
        )
    body = urlencode(
        {
            "grant_type": "client_credentials",
            "client_id": api_key,
            "client_secret": secret_key,
        }
    ).encode("ascii")
    request = Request(
        TOKEN_URL,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    response = _request_json(request, timeout)
    token = response.get("access_token")
    if not token:
        raise OcrError(
            "Baidu OAuth did not return an access token: "
            f"{response.get('error_description') or response.get('error') or 'unknown error'}"
        )
    return str(token)


def _request_json(request: Request, timeout: float) -> dict:
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = response.read()
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise OcrError(f"Baidu OCR HTTP {exc.code}: {detail}") from exc
    except URLError as exc:
        raise OcrError(f"Baidu OCR network error: {exc.reason}") from exc
    try:
        value = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise OcrError("Baidu OCR returned invalid JSON") from exc
    if not isinstance(value, dict):
        raise OcrError("Baidu OCR returned an unexpected response")
    return value
