"""Client HTTP commun : cache disque, reprises, et transport injectable (tests hors-ligne)."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path
from typing import Any

import httpx

log = logging.getLogger(__name__)


class CachedClient:
    """Client JSON avec cache sur disque : chaque appel d'API publique n'est fait qu'une fois."""

    def __init__(
        self,
        base_url: str,
        cache_dir: str | Path = ".cache/external",
        transport: httpx.BaseTransport | None = None,
        timeout: float = 20.0,
        retries: int = 3,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.retries = retries
        self._client = httpx.Client(
            timeout=timeout, transport=transport, headers={"User-Agent": "iard-pricing/1.0"}
        )

    def _key(self, path: str, params: dict[str, Any]) -> Path:
        raw = json.dumps([self.base_url, path, sorted(params.items())], default=str).encode()
        return self.cache_dir / f"{hashlib.sha1(raw).hexdigest()}.json"

    def get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        params = params or {}
        key = self._key(path, params)
        if key.exists():
            return json.loads(key.read_text(encoding="utf-8"))
        last_exc: Exception | None = None
        for attempt in range(self.retries):
            try:
                resp = self._client.get(f"{self.base_url}/{path.lstrip('/')}", params=params)
                if resp.status_code == 429:
                    time.sleep(2**attempt)
                    continue
                resp.raise_for_status()
                data = resp.json()
                key.write_text(json.dumps(data), encoding="utf-8")
                return data
            except (httpx.HTTPError, ValueError) as exc:  # réseau, HTTP, JSON invalide
                last_exc = exc
                log.warning("Appel %s échoué (tentative %d) : %s", path, attempt + 1, exc)
                time.sleep(0.5 * (attempt + 1))
        raise ConnectionError(f"Echec de l'appel {path}") from last_exc
