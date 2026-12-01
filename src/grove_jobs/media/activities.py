import shutil
import stat
from pathlib import Path

from temporalio import activity

from grove_jobs.clients.arr import ArrClient
from grove_jobs.clients.qbittorrent import QbittorrentClient
from grove_jobs.media.models import DownloadEntry, QueueItem
from grove_jobs.settings import Settings, arr_api_key

VIDEO_EXTENSIONS = {".mkv", ".mp4", ".m4v", ".avi", ".ts", ".m2ts", ".mov", ".wmv", ".webm"}


class MediaActivities:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _arr(self, instance: str) -> ArrClient:
        url = self.settings.arr_url_template.format(name=instance)
        return ArrClient(instance, url, arr_api_key(instance))

    @activity.defn
    async def fetch_queue(self, instance: str) -> list[QueueItem]:
        client = self._arr(instance)
        try:
            tag_names = await client.tags()
            records = await client.queue()
        finally:
            await client.aclose()
        items = []
        for rec in records:
            media = rec.get("series") or rec.get("movie") or {}
            messages = [m for sm in rec.get("statusMessages", []) for m in sm.get("messages", [])]
            items.append(
                QueueItem(
                    instance=instance,
                    id=rec["id"],
                    title=rec.get("title", ""),
                    status=rec.get("status", ""),
                    tracked_state=rec.get("trackedDownloadState", ""),
                    tracked_status=rec.get("trackedDownloadStatus", ""),
                    error=rec.get("errorMessage", "") or "",
                    messages=messages,
                    added=rec.get("added"),
                    tags=[tag_names.get(t, "") for t in media.get("tags", [])],
                )
            )
        return items

    @activity.defn
    async def remove_queue_item(self, instance: str, item_id: int) -> None:
        client = self._arr(instance)
        try:
            await client.remove_queue_item(item_id, blocklist=True)
        finally:
            await client.aclose()

    @activity.defn
    async def list_active_paths(self) -> list[str]:
        client = QbittorrentClient(self.settings.qui_url, self.settings.qui_proxy_key)
        try:
            torrents = await client.torrents()
        finally:
            await client.aclose()
        remote = self.settings.remote_downloads_root.rstrip("/")
        local = self.settings.downloads_root.rstrip("/")
        paths = []
        for t in torrents:
            content = (t.get("content_path") or "").rstrip("/")
            if content == remote or content.startswith(remote + "/"):
                paths.append(local + content[len(remote) :])
        return paths

    @activity.defn
    def scan_downloads(self) -> list[DownloadEntry]:
        root = Path(self.settings.downloads_root)
        units: list[Path] = []
        for child in sorted(root.iterdir()):
            if child.is_dir() and child.name in self.settings.category_dirs:
                units.extend(sorted(child.iterdir()))
            elif not child.name.startswith("."):
                units.append(child)
        return [self._summarise(unit) for unit in units]

    @staticmethod
    def _summarise(unit: Path) -> DownloadEntry:
        files = [unit] if unit.is_file() else [p for p in unit.rglob("*") if p.is_file()]
        size = 0
        newest = unit.stat().st_mtime
        videos = hardlinked = 0
        for f in files:
            st = f.stat()
            size += st.st_size
            newest = max(newest, st.st_mtime)
            if f.suffix.lower() in VIDEO_EXTENSIONS and "sample" not in f.name.lower():
                videos += 1
                if st.st_nlink > 1:
                    hardlinked += 1
        return DownloadEntry(str(unit), size, newest, videos, hardlinked)

    @activity.defn
    def delete_download(self, path: str) -> int:
        root = Path(self.settings.downloads_root).resolve()
        target = Path(path).resolve()
        protected = {root, *(root / c for c in self.settings.category_dirs)}
        if root not in target.parents or target in protected:
            raise ValueError(f"refusing to delete {target}: outside {root} or a protected folder")
        if target.is_symlink() or target.is_file():
            size = target.lstat().st_size
            target.unlink()
            return size
        size = sum(p.lstat().st_size for p in target.rglob("*") if stat.S_ISREG(p.lstat().st_mode))
        shutil.rmtree(target)
        return size


def build_activities(settings: Settings) -> list:
    acts = MediaActivities(settings)
    return [
        acts.fetch_queue,
        acts.remove_queue_item,
        acts.list_active_paths,
        acts.scan_downloads,
        acts.delete_download,
    ]
