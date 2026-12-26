"""Bounded in-memory workspace for one local ASGI process.

The registry lock protects lifecycle transitions and admission only. Replay,
investigation and SQLite I/O run outside it. Expired sessions cannot publish
late results. An accepted decision can finish its atomic transaction.
"""

import logging
import secrets
import sqlite3
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from threading import BoundedSemaphore, Lock, RLock
from threading import Event as StopSignal
from time import monotonic
from typing import TypeVar

from incidentpilot.agent.graph import investigate
from incidentpilot.api.contracts import (
    Access,
    ApprovalInput,
    Evidence,
    Finding,
    Incident,
    InvestigationInput,
    InvestigationStatus,
    Lifecycle,
    Page,
    Receipt,
    RunInput,
    RunStatus,
    Sample,
)
from incidentpilot.api.settings import DEFAULT_LIMITS, Limits
from incidentpilot.approval.policy import Conflict, decide
from incidentpilot.config import DEPENDENCIES, WINDOW
from incidentpilot.detection.baseline import read_config, threshold, windows
from incidentpilot.ingest.schema import Event
from incidentpilot.report import verified_payload
from incidentpilot.testbed import Cancelled, run_scenario

log = logging.getLogger(__name__)
ACTIVE = (Lifecycle.QUEUED, Lifecycle.RUNNING)
T = TypeVar("T")


class Failure(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message
        super().__init__(code)


def missing() -> Failure:
    return Failure(404, "NOT_FOUND", "No such resource in this session.")


def limit() -> Failure:
    return Failure(
        429, "CAPACITY", "Local capacity reached. Finish active work or end this session."
    )


def conflict() -> Failure:
    return Failure(409, "CONFLICT", "The operation conflicts with an existing request or decision.")


def uid() -> str:
    return secrets.token_hex(16)


@dataclass(frozen=True)
class ReplayData:
    view: RunStatus
    events: tuple[Event, ...]


@dataclass
class Task:
    deadline: float
    id: str = field(default_factory=uid)
    status: Lifecycle = Lifecycle.QUEUED
    stop: StopSignal = field(default_factory=StopSignal)
    error: str | None = None

    def terminate(self, reason: str | None = None) -> None:
        if self.status in ACTIVE:
            self.stop.set()
            self.status = Lifecycle.FAILED if reason else Lifecycle.CANCELLED
            self.error = reason


@dataclass
class Run(Task):
    data: ReplayData | None = None


@dataclass
class Job(Task):
    incident_id: str = field(kw_only=True)
    report: Finding | None = None


@dataclass
class Workspace:
    last_seen: float
    scope: str = field(default_factory=uid)
    runs: dict[str, Run] = field(default_factory=dict)
    jobs: dict[str, Job] = field(default_factory=dict)
    requests: dict[str, tuple[tuple, str]] = field(default_factory=dict)
    receipts: dict[str, Receipt] = field(default_factory=dict)
    deciding: Lock = field(default_factory=Lock)

    def stop(self) -> None:
        for task in (*self.runs.values(), *self.jobs.values()):
            task.terminate()


def generate(task: Run, body: RunInput) -> ReplayData:
    read_config()  # Reject a changed manifest even if the rule was cached.
    replay = run_scenario(body.scenario_id, body.seed, stop=task.stop)
    rows = windows(replay.events)
    alerts = threshold(rows)
    flagged = {(row.service, row.tick) for row in alerts}
    incident = None
    if alerts:
        incident = Incident(
            incident_id=uid(),
            run_id=task.id,
            opened_tick=min(a.tick for a in alerts),
            affected_services=tuple(sorted({a.service for a in alerts})),
        )
    samples = tuple(
        Sample(
            service=r.service,
            tick=r.tick,
            mean_ms=r.mean_ms,
            peak_ms=r.peak_ms,
            error_rate=r.error_rate,
            alert=(r.service, r.tick) in flagged,
        )
        for r in rows
    )
    view = RunStatus(
        run_id=task.id,
        status=Lifecycle.SUCCEEDED,
        replay_id=replay.run_id,
        incident=incident,
        timeline=samples,
        dependencies=DEPENDENCIES,
        window_seconds=int(WINDOW.total_seconds()),
    )
    return ReplayData(view, replay.events)


class Registry:
    def __init__(self, limits: Limits = DEFAULT_LIMITS, *, clock: Callable[[], float] = monotonic):
        self.limits = limits
        self.clock = clock
        self._lock = RLock()
        self._sessions: dict[str, Workspace] = {}
        self._executor = ThreadPoolExecutor(max_workers=limits.workers, thread_name_prefix="triage")
        self._slots = BoundedSemaphore(limits.pending)
        self._closed = False

    def close(self) -> None:
        with self._lock:
            self._closed = True
            for space in self._sessions.values():
                space.stop()
            self._sessions.clear()
        self._executor.shutdown(wait=True, cancel_futures=True)

    def sweep(self) -> None:
        with self._lock:
            now = self.clock()
            for token, space in list(self._sessions.items()):
                if now - space.last_seen >= self.limits.idle_seconds:
                    space.stop()
                    del self._sessions[token]
                    continue
                for task in (*space.runs.values(), *space.jobs.values()):
                    if now >= task.deadline:
                        task.terminate("JOB_TIMEOUT")

    def create(self) -> Access:
        with self._lock:
            self.sweep()
            if self._closed or len(self._sessions) >= self.limits.sessions:
                raise limit()
            token = secrets.token_urlsafe(32)
            self._sessions[token] = Workspace(self.clock())
            return Access(token=token, idle_seconds=self.limits.idle_seconds)

    def _space(self, token: str) -> Workspace:
        self.sweep()
        space = self._sessions.get(token)
        if space is None:
            raise Failure(401, "SESSION_REQUIRED", "Start a new local session.")
        space.last_seen = self.clock()
        return space

    def end(self, token: str) -> None:
        with self._lock:
            self._space(token).stop()
            del self._sessions[token]

    def _dispatch(self, task: Task, compute: Callable[[], T], store: Callable[[T], None]) -> None:
        if not self._slots.acquire(blocking=False):
            raise limit()

        def work() -> None:
            try:
                with self._lock:
                    if task.status != Lifecycle.QUEUED:
                        return
                    if self.clock() >= task.deadline:
                        task.terminate("JOB_TIMEOUT")
                        return
                    task.status = Lifecycle.RUNNING
                output = compute()
                with self._lock:
                    if self.clock() >= task.deadline:
                        task.terminate("JOB_TIMEOUT")
                    if task.status == Lifecycle.RUNNING:
                        store(output)
                        task.status = Lifecycle.SUCCEEDED
            except Cancelled:
                with self._lock:
                    task.terminate()
            except Exception as exc:
                log.warning("job %s failed (%s)", task.id, type(exc).__name__)
                with self._lock:
                    task.terminate("JOB_FAILED")
            finally:
                self._slots.release()

        try:
            self._executor.submit(work)
        except RuntimeError as exc:
            self._slots.release()
            raise Failure(503, "UNAVAILABLE", "The worker pool is unavailable.") from exc

    @staticmethod
    def _prior(space: Workspace, key: str, signature: tuple) -> str | None:
        previous = space.requests.get(key)
        if previous and previous[0] != signature:
            raise conflict()
        return previous[1] if previous else None

    def submit_run(self, token: str, key: str, body: RunInput) -> RunStatus:
        with self._lock:
            space = self._space(token)
            signature = ("run", body.scenario_id, body.seed)
            prior = self._prior(space, key, signature)
            if prior:
                return self.run(token, prior)
            if len(space.runs) >= self.limits.runs:
                raise limit()
            task = Run(self.clock() + self.limits.job_seconds)

            def save(value: ReplayData) -> None:
                task.data = value

            self._dispatch(task, lambda: generate(task, body), save)
            space.runs[task.id] = task
            space.requests[key] = (signature, task.id)
            return RunStatus(run_id=task.id, status=task.status)

    def run(self, token: str, run_id: str, *, cancel: bool = False) -> RunStatus:
        with self._lock:
            task = self._space(token).runs.get(run_id)
            if not task:
                raise missing()
            if cancel:
                task.terminate()
            if task.data:
                return task.data.view
            return RunStatus(run_id=task.id, status=task.status, error=task.error)

    def incidents(self, token: str, cursor: str | None, size: int) -> Page:
        with self._lock:
            items = [
                t.data.view.incident
                for t in self._space(token).runs.values()
                if t.data and t.data.view.incident
            ]
            start = 0
            if cursor:
                try:
                    start = [i.incident_id for i in items].index(cursor) + 1
                except ValueError as exc:
                    raise missing() from exc
            chunk = tuple(items[start : start + size])
            more = start + size < len(items)
            return Page(items=chunk, next_cursor=chunk[-1].incident_id if more else None)

    @staticmethod
    def _events(space: Workspace, incident_id: str) -> tuple[Event, ...]:
        for run in space.runs.values():
            if (
                run.data
                and run.data.view.incident
                and run.data.view.incident.incident_id == incident_id
            ):
                return run.data.events
        raise missing()

    def submit_job(
        self, token: str, key: str, incident_id: str, body: InvestigationInput
    ) -> InvestigationStatus:
        with self._lock:
            space = self._space(token)
            signature = ("job", incident_id, body.policy_id, body.max_steps)
            prior = self._prior(space, key, signature)
            if prior:
                return self.job(token, prior)
            events = self._events(space, incident_id)
            if len(space.jobs) >= self.limits.investigations:
                raise limit()
            task = Job(self.clock() + self.limits.job_seconds, incident_id=incident_id)

            def compute() -> Finding:
                read_config()
                report = investigate(events, max_steps=body.max_steps)
                return Finding.model_validate(verified_payload(report, events, scope=space.scope))

            def save(value: Finding) -> None:
                task.report = value

            self._dispatch(task, compute, save)
            space.jobs[task.id] = task
            space.requests[key] = (signature, task.id)
            return InvestigationStatus(job_id=task.id, incident_id=incident_id, status=task.status)

    def job(self, token: str, job_id: str, *, cancel: bool = False) -> InvestigationStatus:
        with self._lock:
            space = self._space(token)
            task = space.jobs.get(job_id)
            if not task:
                raise missing()
            if cancel:
                task.terminate()
            action = task.report.proposal if task.report else None
            return InvestigationStatus(
                job_id=task.id,
                incident_id=task.incident_id,
                status=task.status,
                error=task.error,
                report=task.report,
                receipt=space.receipts.get(action.action_id) if action else None,
            )

    def evidence(self, token: str, job_id: str, event_id: str) -> Evidence:
        job = self.job(token, job_id)
        if job.report:
            for event in job.report.evidence:
                if event.id == event_id:
                    return event
        raise missing()

    def approve(self, token: str, action_id: str, body: ApprovalInput) -> Receipt:
        with self._lock:
            space = self._space(token)
            job = self.job(token, body.job_id)
            action = job.report.proposal if job.report else None
            if not action or action.action_id != action_id:
                raise missing()
            events = self._events(space, job.incident_id)
        # One writer per session. Never keep the global lock during SQLite work.
        if not space.deciding.acquire(timeout=2):
            raise limit()
        try:
            with self._lock:
                self._space(token)
                if receipt := space.receipts.get(action_id):
                    if body.decision != receipt.decision:
                        raise conflict()
                    return receipt
            try:
                read_config()
                result = decide(events, action_id, body.decision, scope=space.scope)
                receipt = Receipt.model_validate(result)
            except Conflict as exc:
                raise conflict() from exc
            except (ValueError, OSError, sqlite3.Error, KeyError) as exc:
                raise Failure(
                    503, "DECISION_UNAVAILABLE", "Cannot verify or record this decision."
                ) from exc
            with self._lock:
                space.receipts[action_id] = receipt
            return receipt
        finally:
            space.deciding.release()
