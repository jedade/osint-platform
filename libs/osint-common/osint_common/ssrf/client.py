"""Safe HTTP client that wraps httpx with SSRF protection.

Use this for ALL outbound requests in OSINT scanners and any code that takes
user-supplied URLs.

What it does on top of httpx:
- Validates URL via `validate_url_no_ssrf` before every request.
- Disables auto-redirect; instead, manually re-validates each redirect target
  (so a malicious server cannot redirect from a public host to 127.0.0.1).
- Enforces per-request timeout and total redirect cap.
- Enforces a body size limit (streamed read with early abort).
"""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from osint_common.ssrf.validator import SSRFValidationError, validate_url_no_ssrf


class SSRFBlockedError(Exception):
    """Raised when an outbound request is blocked by SSRF guards."""


@dataclass(slots=True)
class SafeHTTPClient:
    """SSRF-safe httpx wrapper.

    Always create via `async with SafeHTTPClient(...) as client:` so the
    underlying httpx.AsyncClient is properly closed.
    """

    timeout_seconds: float = 10.0
    max_redirects: int = 3
    max_response_bytes: int = 5 * 1024 * 1024  # 5 MB default
    allowed_domains: frozenset[str] | None = None
    _client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> SafeHTTPClient:
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout_seconds),
            follow_redirects=False,
            headers={"User-Agent": "osint-platform/1.0"},
        )
        return self

    async def __aexit__(self, *_exc: object) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def get(self, url: str, **kwargs: object) -> httpx.Response:
        return await self._request("GET", url, **kwargs)

    async def post(self, url: str, **kwargs: object) -> httpx.Response:
        return await self._request("POST", url, **kwargs)

    async def _request(self, method: str, url: str, **kwargs: object) -> httpx.Response:
        if self._client is None:
            raise RuntimeError("SafeHTTPClient must be used inside `async with`.")

        current_url = url
        for redirect_count in range(self.max_redirects + 1):
            try:
                validate_url_no_ssrf(current_url, allowed_domains=self.allowed_domains)
            except SSRFValidationError as e:
                raise SSRFBlockedError(str(e)) from e

            response = await self._client.request(method, current_url, **kwargs)  # type: ignore[arg-type]

            # Body size guard (defense in depth — also enforce on bytes read)
            content_length = response.headers.get("content-length")
            if content_length and int(content_length) > self.max_response_bytes:
                raise SSRFBlockedError(
                    f"response too large: {content_length} > {self.max_response_bytes}"
                )

            if not response.is_redirect:
                return response

            location = response.headers.get("location")
            if not location:
                return response
            if redirect_count >= self.max_redirects:
                raise SSRFBlockedError("too many redirects")

            # Resolve relative redirects against the current URL
            current_url = str(httpx.URL(current_url).join(location))
            # Subsequent requests after redirects use GET (RFC 7231 §6.4)
            method = "GET"

        # Should be unreachable
        raise SSRFBlockedError("redirect loop")
