import logging
from datetime import timedelta

from temporalio.client import (
    Client,
    Schedule,
    ScheduleActionStartWorkflow,
    ScheduleAlreadyRunningError,
    ScheduleIntervalSpec,
    ScheduleOverlapPolicy,
    SchedulePolicy,
    ScheduleSpec,
    ScheduleUpdate,
    ScheduleUpdateInput,
)

from grove_jobs.media.models import DownloadsSweepParams, QueueCleanupParams
from grove_jobs.media.workflows import DownloadsSweepWorkflow, QueueCleanupWorkflow
from grove_jobs.settings import Settings

log = logging.getLogger(__name__)


def desired_schedules(settings: Settings) -> dict[str, Schedule]:
    policy = SchedulePolicy(overlap=ScheduleOverlapPolicy.SKIP)
    return {
        "media-queue-cleanup": Schedule(
            action=ScheduleActionStartWorkflow(
                QueueCleanupWorkflow.run,
                QueueCleanupParams(
                    instances=list(settings.arr_instances),
                    dry_run=settings.dry_run,
                    stalled_hours=settings.stalled_hours,
                ),
                id="media-queue-cleanup",
                task_queue=settings.task_queue,
                execution_timeout=timedelta(minutes=10),
            ),
            spec=ScheduleSpec(
                intervals=[
                    ScheduleIntervalSpec(every=timedelta(minutes=settings.queue_cleanup_every_minutes))
                ]
            ),
            policy=policy,
        ),
        "media-downloads-sweep": Schedule(
            action=ScheduleActionStartWorkflow(
                DownloadsSweepWorkflow.run,
                DownloadsSweepParams(
                    dry_run=settings.dry_run,
                    min_age_hours=settings.sweep_min_age_hours,
                    orphan_report_days=settings.orphan_report_days,
                ),
                id="media-downloads-sweep",
                task_queue=settings.task_queue,
                execution_timeout=timedelta(minutes=30),
            ),
            spec=ScheduleSpec(cron_expressions=[settings.downloads_sweep_cron]),
            policy=policy,
        ),
    }


async def ensure_schedules(client: Client, settings: Settings) -> None:
    for schedule_id, schedule in desired_schedules(settings).items():
        try:
            await client.create_schedule(schedule_id, schedule)
            log.info("created schedule %s", schedule_id)
        except ScheduleAlreadyRunningError:

            def replace(_: ScheduleUpdateInput, new: Schedule = schedule) -> ScheduleUpdate:
                return ScheduleUpdate(schedule=new)

            await client.get_schedule_handle(schedule_id).update(replace)
            log.info("updated schedule %s", schedule_id)
