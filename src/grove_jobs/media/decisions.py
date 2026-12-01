from datetime import datetime

from grove_jobs.media.models import DownloadEntry, QueueDecision, QueueItem, SweepDecision

KEEP_TAG = "keep"
STALL_MARKERS = ("stalled", "no connections", "no seeds", "not seeding")
FAILED_STATES = {"failed", "failedpending"}
WAITING_STATES = {"importpending", "importblocked", "importing"}


def _age_hours(added: str | None, now: datetime) -> float | None:
    if not added:
        return None
    started = datetime.fromisoformat(added.replace("Z", "+00:00"))
    return (now - started).total_seconds() / 3600


def classify_queue_item(item: QueueItem, now: datetime, stalled_hours: float) -> QueueDecision:
    def decide(action: str, reason: str) -> QueueDecision:
        return QueueDecision(item.instance, item.id, item.title, action, reason)

    if KEEP_TAG in item.tags:
        return decide("keep", "tagged keep")

    state = item.tracked_state.lower()
    status = item.status.lower()
    text = " ".join([item.error, *item.messages]).lower()

    if status == "failed" or state in FAILED_STATES:
        return decide("remove", f"download failed: {item.error or state or status}")

    if state in WAITING_STATES:
        if item.tracked_status.lower() == "warning":
            return decide("report", f"import waiting: {item.messages[0] if item.messages else state}")
        return decide("keep", state)

    age = _age_hours(item.added, now)
    if any(marker in text for marker in STALL_MARKERS) or status == "stalled":
        if age is not None and age >= stalled_hours:
            return decide("remove", f"stalled for {age:.1f}h")
        return decide("keep", "stalled, within grace period")

    return decide("keep", status or "ok")


def is_active(path: str, active_paths: set[str]) -> bool:
    for active in active_paths:
        if path == active or path.startswith(active + "/") or active.startswith(path + "/"):
            return True
    return False


def classify_download(
    entry: DownloadEntry,
    active_paths: set[str],
    now_ts: float,
    min_age_hours: float,
    orphan_report_days: float,
) -> SweepDecision:
    def decide(action: str, reason: str) -> SweepDecision:
        return SweepDecision(entry.path, entry.size, action, reason)

    if is_active(entry.path, active_paths):
        return decide("keep", "torrent still on seedbox")

    age_hours = (now_ts - entry.newest_mtime) / 3600
    if age_hours < min_age_hours:
        return decide("keep", f"newer than {min_age_hours:g}h")

    if entry.video_files and entry.hardlinked_video_files == entry.video_files:
        return decide("delete", "imported (all videos hardlinked) and torrent removed")

    if age_hours >= orphan_report_days * 24:
        imported = f"{entry.hardlinked_video_files}/{entry.video_files} videos imported"
        return decide("report", f"torrent removed, not fully imported ({imported})")

    return decide("keep", "waiting for import")
