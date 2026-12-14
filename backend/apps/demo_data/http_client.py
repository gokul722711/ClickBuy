"""Resilient stdlib HTTP client with timeouts, retries, rate limiting, and local caching."""

import hashlib
import json
import time
import urllib.error
import urllib.request
from pathlib import Path


class HttpClientError(Exception):
    """Raised when an HTTP request fails after configured retries."""

    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


class ResilientHttpClient:
    """HTTP client enforcing explicit timeouts, retries/backoff, rate limits, and disk cache."""

    def __init__(
        self,
        *,
        cache_dir=None,
        timeout=10.0,
        max_retries=3,
        backoff_seconds=0.5,
        min_interval_seconds=0.25,
        user_agent="ClickBuy-DemoData-Staging/1.1 (+https://clickbuy.local)",
        opener=None,
        sleep_fn=None,
        clock_fn=None,
    ):
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.timeout = float(timeout)
        self.max_retries = int(max_retries)
        self.backoff_seconds = float(backoff_seconds)
        self.min_interval_seconds = float(min_interval_seconds)
        self.user_agent = user_agent
        self.opener = opener or urllib.request.urlopen
        self.sleep_fn = sleep_fn or time.sleep
        self.clock_fn = clock_fn or time.monotonic
        self._last_request_at = None

    def _cache_key(self, source_id, url, is_binary):
        digest = hashlib.sha256(f"{source_id}:{url}".encode("utf-8")).hexdigest()
        ext = "bin" if is_binary else "json"
        return digest, ext

    def _cache_paths(self, source_id, url, is_binary):
        if self.cache_dir is None:
            return None, None
        digest, ext = self._cache_key(source_id, url, is_binary)
        subdir = self.cache_dir / source_id
        return subdir / f"{digest}.{ext}", subdir / f"{digest}.meta.json"

    def _wait_rate_limit(self):
        if self._last_request_at is not None and self.min_interval_seconds > 0:
            elapsed = self.clock_fn() - self._last_request_at
            remaining = self.min_interval_seconds - elapsed
            if remaining > 0:
                self.sleep_fn(remaining)
        self._last_request_at = self.clock_fn()

    def get_bytes(self, url, *, source_id="default", extra_headers=None, is_binary=True):
        """Fetch bytes with optional disk caching, rate limit, timeout, and retries."""
        data_path, meta_path = self._cache_paths(source_id, url, is_binary)
        if data_path is not None and data_path.exists():
            return data_path.read_bytes(), True

        headers = {"User-Agent": self.user_agent}
        if extra_headers:
            headers.update(extra_headers)

        req = urllib.request.Request(url, headers=headers, method="GET")
        last_exc = None
        for attempt in range(self.max_retries + 1):
            self._wait_rate_limit()
            try:
                with self.opener(req, timeout=self.timeout) as resp:
                    status = getattr(resp, "status", 200)
                    body = resp.read()
                if status >= 400:
                    raise urllib.error.HTTPError(url, status, "HTTP error", {}, None)
                if data_path is not None:
                    data_path.parent.mkdir(parents=True, exist_ok=True)
                    tmp_path = data_path.with_suffix(data_path.suffix + ".tmp")
                    tmp_path.write_bytes(body)
                    tmp_path.replace(data_path)
                    if meta_path is not None:
                        meta_path.write_text(
                            json.dumps(
                                {"source_id": source_id, "url": url, "bytes": len(body)},
                                sort_keys=True,
                            ),
                            encoding="utf-8",
                        )
                return body, False
            except urllib.error.HTTPError as exc:
                last_exc = exc
                if exc.code not in {429, 500, 502, 503, 504} or attempt >= self.max_retries:
                    raise HttpClientError(
                        f"HTTP {exc.code} fetching {source_id} URL", status_code=exc.code
                    ) from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_exc = exc
                if attempt >= self.max_retries:
                    raise HttpClientError(
                        f"Network error fetching {source_id}: {type(exc).__name__}"
                    ) from exc

            if self.backoff_seconds > 0:
                self.sleep_fn(self.backoff_seconds * (2**attempt))

        raise HttpClientError(f"Exhausted retries fetching {source_id}: {last_exc}")

    def get_json(self, url, *, source_id="default", extra_headers=None):
        """Fetch and decode JSON response safely."""
        body, from_cache = self.get_bytes(
            url, source_id=source_id, extra_headers=extra_headers, is_binary=False
        )
        try:
            return json.loads(body.decode("utf-8")), from_cache
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise HttpClientError(f"Invalid JSON payload from {source_id}: {exc}") from exc
