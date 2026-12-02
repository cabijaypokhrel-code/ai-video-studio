"""Publishing & scheduling hooks (future integration).

Every finished video folder already contains everything a platform upload needs
(video.mp4, thumbnail.jpg / cover.jpg, title.txt, description.txt, hashtags.txt,
subtitles.srt). This module defines the interface each platform adapter
implements plus a simple JSON schedule queue.

Status: interface + queue are implemented and tested; the platform adapters are
NOT implemented yet because each requires the account owner's OAuth app
credentials and platform review:
  - YouTube:   YouTube Data API v3 `videos.insert` (OAuth, scope youtube.upload)
  - TikTok:    Content Posting API (app review required)
  - Instagram: Instagram Graph API (Business/Creator account + Facebook app)
  - Facebook:  Graph API `/{page-id}/videos`
"""
from __future__ import annotations

import json
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ..config import settings


@dataclass
class PostPackage:
    folder: str
    video: str
    title: str
    description: str
    hashtags: list[str]
    thumbnail: str = ""
    cover: str = ""
    subtitles: str = ""

    @staticmethod
    def from_folder(folder: str | Path) -> "PostPackage":
        f = Path(folder)
        meta = json.loads((f / "metadata.json").read_text(encoding="utf-8"))
        cover = f / "cover.jpg"
        return PostPackage(folder=str(f), video=str(f / "video.mp4"), title=meta["title"],
                           description=meta["description"], hashtags=meta.get("hashtags", []),
                           thumbnail=str(f / "thumbnail.jpg"), cover=str(cover) if cover.exists() else "",
                           subtitles=str(f / "subtitles.srt"))


class Publisher(ABC):
    platform = "base"

    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    def publish(self, pkg: PostPackage, privacy: str = "private") -> str:
        """Upload and return the platform's post URL/id."""


class _NotImplementedPublisher(Publisher):
    def is_configured(self) -> bool:
        return False

    def publish(self, pkg: PostPackage, privacy: str = "private") -> str:
        raise NotImplementedError(f"{self.platform} publishing is not implemented yet – see module docstring")


class YouTubePublisher(_NotImplementedPublisher):
    platform = "youtube"


class TikTokPublisher(_NotImplementedPublisher):
    platform = "tiktok"


class InstagramPublisher(_NotImplementedPublisher):
    platform = "instagram"


class FacebookPublisher(_NotImplementedPublisher):
    platform = "facebook"


PUBLISHERS = {p.platform: p for p in (YouTubePublisher, TikTokPublisher, InstagramPublisher, FacebookPublisher)}


@dataclass
class ScheduledPost:
    folder: str
    platform: str
    publish_at: float                     # unix timestamp
    privacy: str = "private"
    status: str = "pending"               # pending | done | failed
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    result: str = ""


def _queue_path() -> Path:
    return settings.output_dir / "schedule.json"


def load_queue() -> list[ScheduledPost]:
    p = _queue_path()
    if not p.exists():
        return []
    return [ScheduledPost(**x) for x in json.loads(p.read_text(encoding="utf-8"))]


def save_queue(q: list[ScheduledPost]) -> None:
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    _queue_path().write_text(json.dumps([asdict(x) for x in q], indent=1), encoding="utf-8")


def schedule(folder: str, platform: str, publish_at: float, privacy: str = "private") -> ScheduledPost:
    if platform not in PUBLISHERS:
        raise ValueError(f"unknown platform {platform}")
    q = load_queue()
    item = ScheduledPost(folder=folder, platform=platform, publish_at=publish_at, privacy=privacy)
    q.append(item)
    save_queue(q)
    return item


def run_due(now: float | None = None) -> list[ScheduledPost]:
    """Publish every due item (call from cron / a scheduler loop)."""
    now = now or time.time()
    q = load_queue()
    ran = []
    for item in q:
        if item.status != "pending" or item.publish_at > now:
            continue
        pub = PUBLISHERS[item.platform]()
        try:
            if not pub.is_configured():
                raise RuntimeError(f"{item.platform} publisher not configured")
            item.result = pub.publish(PostPackage.from_folder(item.folder), item.privacy)
            item.status = "done"
        except Exception as e:
            item.status, item.result = "failed", str(e)
        ran.append(item)
    save_queue(q)
    return ran
