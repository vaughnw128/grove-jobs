import uuid
from datetime import UTC, datetime, timedelta

import pytest
from temporalio import activity
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from grove_jobs.media.models import (
    DownloadEntry,
    DownloadsSweepParams,
    QueueCleanupParams,
    QueueItem,
)
from grove_jobs.media.workflows import DownloadsSweepWorkflow, QueueCleanupWorkflow


@pytest.fixture(scope="module")
async def env():
    async with await WorkflowEnvironment.start_time_skipping() as e:
        yield e


def make_queue_activities(removed: list):
    @activity.defn(name="fetch_queue")
    async def fetch_queue(instance: str) -> list[QueueItem]:
        old = (datetime.now(UTC) - timedelta(hours=10)).isoformat()
        if instance == "broken":
            raise RuntimeError("down")
        return [
            QueueItem(instance, 1, "failed", "failed", "", "error", "boom", [], old, []),
            QueueItem(instance, 2, "stalled", "warning", "downloading", "warning", "", ["stalled"], old, []),
            QueueItem(instance, 3, "kept", "failed", "", "error", "boom", [], old, ["keep"]),
            QueueItem(
                instance, 4, "blocked", "completed", "importBlocked", "warning", "", ["No files"], old, []
            ),
        ]

    @activity.defn(name="remove_queue_item")
    async def remove_queue_item(instance: str, item_id: int) -> None:
        removed.append((instance, item_id))

    return [fetch_queue, remove_queue_item]


async def run_queue(env, dry_run: bool, instances: list[str]):
    removed: list = []
    queue = f"q-{uuid.uuid4()}"
    async with Worker(
        env.client,
        task_queue=queue,
        workflows=[QueueCleanupWorkflow],
        activities=make_queue_activities(removed),
    ):
        report = await env.client.execute_workflow(
            QueueCleanupWorkflow.run,
            QueueCleanupParams(instances=instances, dry_run=dry_run, stalled_hours=6),
            id=f"wf-{uuid.uuid4()}",
            task_queue=queue,
        )
    return report, removed


async def test_queue_cleanup_dry_run_removes_nothing(env):
    report, removed = await run_queue(env, True, ["radarr"])
    assert removed == []
    assert sorted(d.id for d in report.removed) == [1, 2]
    assert [d.id for d in report.needs_attention] == [4]


async def test_queue_cleanup_live_removes_and_survives_broken_instance(env):
    report, removed = await run_queue(env, False, ["broken", "sonarr"])
    assert sorted(removed) == [("sonarr", 1), ("sonarr", 2)]
    assert len(report.errors) == 1 and report.errors[0].startswith("broken")


def make_sweep_activities(deleted: list, now_ts: float):
    @activity.defn(name="list_active_paths")
    async def list_active_paths() -> list[str]:
        return ["/d/radarr/Seeding"]

    @activity.defn(name="scan_downloads")
    def scan_downloads() -> list[DownloadEntry]:
        old = now_ts - 5 * 86400
        return [
            DownloadEntry("/d/radarr/Seeding", 100, old, 1, 1),
            DownloadEntry("/d/radarr/Done", 200, old, 1, 1),
            DownloadEntry("/d/sonarr/Orphan", 300, old, 2, 0),
        ]

    @activity.defn(name="delete_download")
    def delete_download(path: str) -> int:
        deleted.append(path)
        return 200

    return [list_active_paths, scan_downloads, delete_download]


@pytest.mark.parametrize("dry_run", [True, False])
async def test_downloads_sweep(env, dry_run):
    import concurrent.futures

    deleted: list = []
    queue = f"s-{uuid.uuid4()}"
    now_ts = datetime.now(UTC).timestamp()
    with concurrent.futures.ThreadPoolExecutor() as ex:
        async with Worker(
            env.client,
            task_queue=queue,
            workflows=[DownloadsSweepWorkflow],
            activities=make_sweep_activities(deleted, now_ts),
            activity_executor=ex,
        ):
            report = await env.client.execute_workflow(
                DownloadsSweepWorkflow.run,
                DownloadsSweepParams(dry_run=dry_run, min_age_hours=24, orphan_report_days=3),
                id=f"wf-{uuid.uuid4()}",
                task_queue=queue,
            )
    assert [d.path for d in report.deleted] == ["/d/radarr/Done"]
    assert [d.path for d in report.orphans] == ["/d/sonarr/Orphan"]
    assert deleted == ([] if dry_run else ["/d/radarr/Done"])
    assert report.freed_bytes == (0 if dry_run else 200)
