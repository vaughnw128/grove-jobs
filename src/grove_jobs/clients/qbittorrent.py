from typing import Any

import httpx


class QbittorrentClient:
    """qBittorrent Web API reached through qui's per-client proxy (`/proxy/<key>`)."""

    def __init__(self, qui_url: str, proxy_key: str, timeout: float = 30.0) -> None:
        if not proxy_key:
            raise RuntimeError("GROVE_QUI_PROXY_KEY is not set")
        self._http = httpx.AsyncClient(base_url=f"{qui_url.rstrip('/')}/proxy/{proxy_key}", timeout=timeout)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def torrents(self) -> list[dict[str, Any]]:
        resp = await self._http.get("/api/v2/torrents/info")
        if resp.status_code == 403:
            login = await self._http.post("/api/v2/auth/login", data={"username": "", "password": ""})
            login.raise_for_status()
            resp = await self._http.get("/api/v2/torrents/info")
        resp.raise_for_status()
        return resp.json()
