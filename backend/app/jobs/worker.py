"""Managed background scheduler and durable worker loop with graceful shutdown."""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.embeddings.provider import BgeSmallOnnxProvider, EmbeddingProvider
from app.jobs.queue import enqueue_due_sync_jobs, run_worker_once
from app.jobs.sync_runner import run_reliable_sync_job


class DurableWorkerService:
    """Single-worker background loop for scheduled sync & durable job execution."""

    def __init__(
        self,
        session_factory: sessionmaker,
        settings: Settings,
        *,
        workspaces: tuple[tuple[str, tuple[str, ...]], ...] = (
            ("demo-payment", ("payment-reader", "default")),
            ("demo-restricted", ("restricted",)),
        ),
        embedding_provider_factory: Callable[[], EmbeddingProvider] | None = None,
        poll_interval_seconds: float = 5.0,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._workspaces = workspaces
        self._embedding_provider_factory = embedding_provider_factory or (
            lambda: BgeSmallOnnxProvider(model_id=settings.dense_model)
        )
        self._poll_interval_seconds = max(0.1, poll_interval_seconds)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._embedding_provider: EmbeddingProvider | None = None
        self.worker_id = "sarathi-worker-1"

    def _get_embedding_provider(self) -> EmbeddingProvider:
        if self._embedding_provider is None:
            self._embedding_provider = self._embedding_provider_factory()
        return self._embedding_provider

    def tick(self, *, now: datetime | None = None) -> int:
        """Run one scheduler + worker claim/execute cycle across authorized workspaces."""
        ts = now or datetime.now(UTC)
        processed = 0
        for workspace_id, scope_keys in self._workspaces:
            if self._settings.sync_scheduler_enabled:
                with self._session_factory() as session:
                    with session.begin():
                        from app.storage.rls import set_rls_context

                        set_rls_context(session, workspace_id, scope_keys)
                        enqueue_due_sync_jobs(
                            session,
                            workspace_id=workspace_id,
                            settings=self._settings,
                            now=ts,
                        )
            ran = run_worker_once(
                self._session_factory,
                worker_id=self.worker_id,
                workspace_id=workspace_id,
                scope_keys=scope_keys,
                settings=self._settings,
                now_fn=lambda: ts,
                handler=lambda job, ws=workspace_id, sk=scope_keys: run_reliable_sync_job(
                    self._session_factory,
                    settings=self._settings,
                    workspace_id=ws,
                    scope_keys=sk,
                    source_type=job.source_type or "github",
                    embedding_provider=self._get_embedding_provider(),
                    existing_job_id=job.id,
                    now=ts,
                ),
            )
            if ran:
                processed += 1
        return processed

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.tick()
            except Exception:
                pass
            self._stop_event.wait(self._poll_interval_seconds)

    def start(self) -> bool:
        """Start the background worker thread only when sync_scheduler_enabled=True."""
        if not self._settings.sync_scheduler_enabled:
            return False
        if self._thread is not None and self._thread.is_alive():
            return True
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._loop, name="sarathi-durable-worker", daemon=True
        )
        self._thread.start()
        return True

    def stop(self, timeout: float = 5.0) -> None:
        """Signal cooperative stop and wait for clean thread shutdown."""
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)
        self._thread = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()
