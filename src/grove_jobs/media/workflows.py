from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from grove_jobs.media.activities import MediaActivities
    from grove_jobs.media.decisions import classify_download, classify_queue_item
    from grove_jobs.media.models import (
        DownloadsSweepParams,
        DownloadsSweepReport,
        QueueCleanupParams,
        QueueCleanupReport,
    )

API_RETRY = RetryPolicy(maximum_attempts=3, initial_interval=timedelta(seconds=5))
NO_RETRY = RetryPolicy(maximum_attempts=1)


@workflow.defn
class QueueCleanupWorkflow:
    @workflow.run
    async def run(self, params: QueueCleanupParams) -> QueueCleanupReport:
        report = QueueCleanupReport(dry_run=params.dry_run)
        now = workflow.now()
        for instance in params.instances:
            try:
                items = await workflow.execute_activity_method(
                    MediaActivities.fetch_queue,
                    instance,
                    start_to_close_timeout=timedelta(minutes=2),
                    retry_policy=API_RETRY,
                )
            except Exception as exc:
                report.errors.append(f"{instance}: queue fetch failed: {exc}")
                continue
            for item in items:
                decision = classify_queue_item(item, now, params.stalled_hours)
                if decision.action == "report":
                    report.needs_attention.append(decision)
                elif decision.action == "remove":
                    if not params.dry_run:
                        try:
                            await workflow.execute_activity_method(
                                MediaActivities.remove_queue_item,
                                args=[instance, item.id],
                                start_to_close_timeout=timedelta(minutes=1),
                                retry_policy=API_RETRY,
                            )
                        except Exception as exc:
                            report.errors.append(f"{instance}: remove {item.id} failed: {exc}")
                            continue
                    report.removed.append(decision)
        workflow.logger.info(
            "queue cleanup done",
            extra={
                "dry_run": params.dry_run,
                "removed": len(report.removed),
                "attention": len(report.needs_attention),
                "errors": len(report.errors),
            },
        )
        return report


@workflow.defn
class DownloadsSweepWorkflow:
    @workflow.run
    async def run(self, params: DownloadsSweepParams) -> DownloadsSweepReport:
        report = DownloadsSweepReport(dry_run=params.dry_run)
        active = await workflow.execute_activity_method(
            MediaActivities.list_active_paths,
            start_to_close_timeout=timedelta(minutes=2),
            retry_policy=API_RETRY,
        )
        entries = await workflow.execute_activity_method(
            MediaActivities.scan_downloads,
            start_to_close_timeout=timedelta(minutes=10),
            retry_policy=API_RETRY,
        )
        now_ts = workflow.now().timestamp()
        active_set = set(active)
        for entry in entries:
            decision = classify_download(
                entry, active_set, now_ts, params.min_age_hours, params.orphan_report_days
            )
            if decision.action == "report":
                report.orphans.append(decision)
            elif decision.action == "delete":
                if not params.dry_run:
                    try:
                        freed = await workflow.execute_activity_method(
                            MediaActivities.delete_download,
                            entry.path,
                            start_to_close_timeout=timedelta(minutes=5),
                            retry_policy=NO_RETRY,
                        )
                    except Exception as exc:
                        report.errors.append(f"delete {entry.path} failed: {exc}")
                        continue
                    report.freed_bytes += freed
                report.deleted.append(decision)
        workflow.logger.info(
            "downloads sweep done",
            extra={
                "dry_run": params.dry_run,
                "deleted": len(report.deleted),
                "orphans": len(report.orphans),
                "freed_bytes": report.freed_bytes,
            },
        )
        return report
