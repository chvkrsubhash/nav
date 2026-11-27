"""Controlled HTTP client with timeouts, exponential backoff, 429 Retry-After, ETag, and size limits."""

from __future__ import annotations

import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Optional


@dataclass
class FetchResult:
    status_code: int
    content: bytes
    etag: Optional[str] = None
    last_modified: Optional[str] = None
    not_modified: bool = False


def responsible_fetch(
    url: str,
    timeout: int = 30,
    max_retries: int = 3,
    max_bytes: int = 25 * 1024 * 1024,
    etag: Optional[str] = None,
    last_modified: Optional[str] = None,
    rate_limit_seconds: float = 2.0,
) -> FetchResult:
    """Fetch a permitted URL responsibly with backoff, 429 handling, conditional headers, and size caps."""
    headers = {"User-Agent": "NAVResearch/1.0 (Personal Educational Research)"}
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified

    last_exc: Optional[Exception] = None
    for attempt in range(max_retries):
        if attempt > 0:
            time.sleep(min(30.0, rate_limit_seconds * (2 ** (attempt - 1))))

        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                cl_hdr = resp.headers.get("Content-Length")
                if cl_hdr and int(cl_hdr) > max_bytes:
                    raise ValueError(f"Download size {cl_hdr} exceeds limit {max_bytes} bytes.")

                chunks: list[bytes] = []
                total = 0
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError(f"Streamed download exceeded limit {max_bytes} bytes.")
                    chunks.append(chunk)

                return FetchResult(
                    status_code=resp.status,
                    content=b"".join(chunks),
                    etag=resp.headers.get("ETag"),
                    last_modified=resp.headers.get("Last-Modified"),
                    not_modified=False,
                )
        except urllib.error.HTTPError as exc:
            if exc.code == 304:
                return FetchResult(status_code=304, content=b"", etag=etag, last_modified=last_modified, not_modified=True)
            if exc.code == 429:
                retry_after = exc.headers.get("Retry-After")
                wait_s = min(60.0, float(retry_after)) if retry_after and retry_after.isdigit() else 10.0 * (attempt + 1)
                time.sleep(wait_s)
                last_exc = exc
                continue
            if exc.code in (401, 403):
                # Access rejected: stop immediately without retrying
                raise PermissionError(f"Access rejected (HTTP {exc.code}) by {url}") from exc
            last_exc = exc
        except (urllib.error.URLError, TimeoutError) as exc:
            last_exc = exc

    raise RuntimeError(f"Failed to fetch {url} after {max_retries} attempts: {last_exc}")

