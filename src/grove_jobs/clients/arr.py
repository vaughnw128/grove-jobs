from typing import Any

import httpx


class ArrClient:
    """Minimal Sonarr/Radarr v3 API client for queue maintenance."""

    def __init__(self, name: str, base_url: str, api_key: str, timeout: float = 30.0) -> None:
        self.name = name
        self.kind = "sonarr" if name.startswith("sonarr") else "radarr"
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"X-Api-Key": api_key},
            timeout=timeout,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def tags(self) -> dict[int, str]:
        resp = await self._http.get("/api/v3/tag")
        resp.raise_for_status()
        return {t["id"]: t["label"] for t in resp.json()}

    async def queue(self, page_size: int = 200) -> list[dict[str, Any]]:
        media_flag = "includeSeries" if self.kind == "sonarr" else "includeMovie"
        unknown_flag = "includeUnknownSeriesItems" if self.kind == "sonarr" else "includeUnknownMovieItems"
        records: list[dict[str, Any]] = []
        page = 1
        while True:
            resp = await self._http.get(
                "/api/v3/queue",
                params={"page": page, "pageSize": page_size, media_flag: "true", unknown_flag: "true"},
            )
            resp.raise_for_status()
            body = resp.json()
            records.extend(body.get("records", []))
            if page * page_size >= body.get("totalRecords", 0):
                return records
            page += 1

    async def remove_queue_item(self, item_id: int, *, blocklist: bool = True) -> None:
        resp = await self._http.delete(
            f"/api/v3/queue/{item_id}",
            params={
                "removeFromClient": "true",
                "blocklist": str(blocklist).lower(),
                "skipRedownload": "false",
            },
        )
        resp.raise_for_status()
