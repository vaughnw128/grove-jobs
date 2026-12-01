from dataclasses import dataclass, field


@dataclass
class QueueItem:
    instance: str
    id: int
    title: str
    status: str
    tracked_state: str
    tracked_status: str
    error: str
    messages: list[str]
    added: str | None
    tags: list[str]


@dataclass
class QueueDecision:
    instance: str
    id: int
    title: str
    action: str
    reason: str


@dataclass
class QueueCleanupParams:
    instances: list[str] = field(default_factory=list)
    dry_run: bool = True
    stalled_hours: float = 6.0


@dataclass
class QueueCleanupReport:
    dry_run: bool
    removed: list[QueueDecision] = field(default_factory=list)
    needs_attention: list[QueueDecision] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass
class DownloadEntry:
    path: str
    size: int
    newest_mtime: float
    video_files: int
    hardlinked_video_files: int


@dataclass
class SweepDecision:
    path: str
    size: int
    action: str
    reason: str


@dataclass
class DownloadsSweepParams:
    dry_run: bool = True
    min_age_hours: float = 24.0
    orphan_report_days: float = 3.0


@dataclass
class DownloadsSweepReport:
    dry_run: bool
    deleted: list[SweepDecision] = field(default_factory=list)
    orphans: list[SweepDecision] = field(default_factory=list)
    freed_bytes: int = 0
    errors: list[str] = field(default_factory=list)
