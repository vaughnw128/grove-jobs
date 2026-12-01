import os
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GROVE_")

    temporal_address: str = "temporal-frontend.applications.svc.cluster.local:7233"
    temporal_namespace: str = "default"
    task_queue: str = "grove-jobs"
    metrics_bind: str = "0.0.0.0:9000"

    dry_run: bool = True

    arr_instances: list[str] = ["radarr", "radarr-4k", "sonarr", "sonarr-4k"]
    arr_url_template: str = "http://{name}"

    qui_url: str = "http://qui"
    qui_proxy_key: str = ""

    downloads_root: str = "/media/downloads/qbittorrent"
    remote_downloads_root: str = "/home35/wauhn/downloads"
    category_dirs: list[str] = ["radarr", "radarr-4k", "sonarr", "sonarr-4k", "prowlarr"]

    stalled_hours: float = 6.0
    sweep_min_age_hours: float = 24.0
    orphan_report_days: float = 3.0

    queue_cleanup_every_minutes: int = 15
    downloads_sweep_cron: str = "0 5 * * *"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def arr_api_key(instance: str) -> str:
    var = f"{instance.upper().replace('-', '_')}_API_KEY"
    key = os.environ.get(var, "")
    if not key:
        raise RuntimeError(f"{var} is not set")
    return key
