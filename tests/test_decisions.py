from datetime import UTC, datetime, timedelta

from grove_jobs.media.decisions import classify_download, classify_queue_item, is_active
from grove_jobs.media.models import DownloadEntry, QueueItem

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def item(**kw) -> QueueItem:
    base = dict(
        instance="radarr",
        id=1,
        title="Movie",
        status="downloading",
        tracked_state="downloading",
        tracked_status="ok",
        error="",
        messages=[],
        added=(NOW - timedelta(hours=1)).isoformat(),
        tags=[],
    )
    base.update(kw)
    return QueueItem(**base)


def test_keep_tag_wins_over_failure():
    assert classify_queue_item(item(status="failed", tags=["keep"]), NOW, 6).action == "keep"


def test_failed_download_removed():
    assert classify_queue_item(item(status="failed", error="boom"), NOW, 6).action == "remove"


def test_failed_pending_removed():
    assert classify_queue_item(item(tracked_state="failedPending"), NOW, 6).action == "remove"


def test_stalled_within_grace_kept():
    d = classify_queue_item(item(status="warning", messages=["The download is stalled"]), NOW, 6)
    assert d.action == "keep"


def test_stalled_past_grace_removed():
    old = (NOW - timedelta(hours=7)).isoformat()
    d = classify_queue_item(item(status="warning", messages=["Stalled - no connections"], added=old), NOW, 6)
    assert d.action == "remove"
    assert "stalled for 7.0h" in d.reason


def test_import_blocked_warning_reported_not_removed():
    d = classify_queue_item(
        item(tracked_state="importBlocked", tracked_status="warning", messages=["No files found"]), NOW, 6
    )
    assert d.action == "report"


def test_import_pending_without_warning_kept():
    assert classify_queue_item(item(tracked_state="importPending"), NOW, 6).action == "keep"


def test_healthy_download_kept():
    assert classify_queue_item(item(), NOW, 6).action == "keep"


def test_is_active_matches_parent_child_and_exact():
    active = {"/d/radarr/Movie.2020"}
    assert is_active("/d/radarr/Movie.2020", active)
    assert is_active("/d/radarr/Movie.2020/movie.mkv", active)
    assert is_active("/d/radarr", active)
    assert not is_active("/d/radarr/Movie.2020.Other", active)


def entry(path="/d/radarr/X", mtime_hours_ago=48, videos=1, linked=1) -> DownloadEntry:
    return DownloadEntry(path, 10, NOW.timestamp() - mtime_hours_ago * 3600, videos, linked)


def test_active_torrent_kept():
    d = classify_download(entry(), {"/d/radarr/X"}, NOW.timestamp(), 24, 3)
    assert (d.action, d.reason) == ("keep", "torrent still on seedbox")


def test_imported_and_gone_deleted():
    assert classify_download(entry(), set(), NOW.timestamp(), 24, 3).action == "delete"


def test_too_new_kept():
    assert classify_download(entry(mtime_hours_ago=2), set(), NOW.timestamp(), 24, 3).action == "keep"


def test_partially_imported_old_reported():
    d = classify_download(entry(mtime_hours_ago=100, videos=12, linked=3), set(), NOW.timestamp(), 24, 3)
    assert d.action == "report"


def test_not_imported_recent_kept():
    d = classify_download(entry(mtime_hours_ago=30, videos=1, linked=0), set(), NOW.timestamp(), 24, 3)
    assert d.action == "keep"


def test_no_video_files_never_auto_deleted():
    d = classify_download(entry(mtime_hours_ago=100, videos=0, linked=0), set(), NOW.timestamp(), 24, 3)
    assert d.action == "report"
