"""Notification Center: store + push + dispatcher bitta joyda."""
from __future__ import annotations

from typing import Callable
from zoneinfo import ZoneInfo

from ..db import Database
from .dispatcher import Dispatcher
from .push import FCMPush, NullPush
from .store import NotifyStore


class NotificationCenter:
    def __init__(self, db: Database, tz: ZoneInfo, push: FCMPush | NullPush | None = None,
                 telegram: Callable[[str], None] | None = None, public_url: str = ""):
        self.tz = tz
        self.public_url = public_url.rstrip("/")
        self.store = NotifyStore(db)
        self.push = push or NullPush()
        self.dispatcher = Dispatcher(self.store, self.push, tz, telegram)

    def set_telegram(self, fn: Callable[[str], None]) -> None:
        self.dispatcher.telegram = fn
