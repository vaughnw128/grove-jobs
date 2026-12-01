import httpx
import respx

from grove_jobs.clients.arr import ArrClient
from grove_jobs.clients.qbittorrent import QbittorrentClient


@respx.mock
async def test_arr_queue_paginates_and_sends_key():
    route = respx.get("http://radarr/api/v3/queue").mock(
        side_effect=[
            httpx.Response(200, json={"totalRecords": 3, "records": [{"id": 1}, {"id": 2}]}),
            httpx.Response(200, json={"totalRecords": 3, "records": [{"id": 3}]}),
        ]
    )
    client = ArrClient("radarr", "http://radarr", "k")
    records = await client.queue(page_size=2)
    await client.aclose()
    assert [r["id"] for r in records] == [1, 2, 3]
    assert route.calls[0].request.headers["X-Api-Key"] == "k"
    assert route.calls[0].request.url.params["includeMovie"] == "true"


@respx.mock
async def test_sonarr_uses_series_flag_and_remove_blocklists():
    q = respx.get("http://sonarr-4k/api/v3/queue").mock(
        return_value=httpx.Response(200, json={"totalRecords": 0, "records": []})
    )
    rm = respx.delete("http://sonarr-4k/api/v3/queue/7").mock(return_value=httpx.Response(200))
    client = ArrClient("sonarr-4k", "http://sonarr-4k", "k")
    await client.queue()
    await client.remove_queue_item(7)
    await client.aclose()
    assert q.calls[0].request.url.params["includeSeries"] == "true"
    params = rm.calls[0].request.url.params
    assert (params["removeFromClient"], params["blocklist"]) == ("true", "true")


@respx.mock
async def test_qbittorrent_logs_in_on_403():
    info = respx.get("http://qui/proxy/abc/api/v2/torrents/info").mock(
        side_effect=[httpx.Response(403), httpx.Response(200, json=[{"content_path": "/x"}])]
    )
    login = respx.post("http://qui/proxy/abc/api/v2/auth/login").mock(return_value=httpx.Response(200))
    client = QbittorrentClient("http://qui", "abc")
    assert await client.torrents() == [{"content_path": "/x"}]
    await client.aclose()
    assert login.called and info.call_count == 2
