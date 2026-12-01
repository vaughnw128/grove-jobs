import asyncio
import concurrent.futures
import logging

from temporalio.client import Client
from temporalio.runtime import PrometheusConfig, Runtime, TelemetryConfig
from temporalio.worker import Worker

from grove_jobs.media.activities import build_activities
from grove_jobs.media.workflows import DownloadsSweepWorkflow, QueueCleanupWorkflow
from grove_jobs.schedules import ensure_schedules
from grove_jobs.settings import get_settings

WORKFLOWS = [QueueCleanupWorkflow, DownloadsSweepWorkflow]


async def run() -> None:
    settings = get_settings()
    runtime = Runtime(telemetry=TelemetryConfig(metrics=PrometheusConfig(bind_address=settings.metrics_bind)))
    client = await Client.connect(
        settings.temporal_address, namespace=settings.temporal_namespace, runtime=runtime
    )
    await ensure_schedules(client, settings)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        worker = Worker(
            client,
            task_queue=settings.task_queue,
            workflows=WORKFLOWS,
            activities=build_activities(settings),
            activity_executor=executor,
        )
        logging.getLogger(__name__).info(
            "worker started on %s (dry_run=%s)", settings.task_queue, settings.dry_run
        )
        await worker.run()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    asyncio.run(run())


if __name__ == "__main__":
    main()
