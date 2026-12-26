"""The public contract contains no raw records, fault labels or filesystem paths."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from incidentpilot.agent.tools import MAX_STEPS, Audit
from incidentpilot.approval.policy import Decision, Proposal
from incidentpilot.detection.baseline import Episode
from incidentpilot.ingest.schema import Kind
from incidentpilot.rca.graph_ranker import Hypothesis
from incidentpilot.retrieval.hybrid import Passage
from incidentpilot.testbed import Scenario

Identifier = Annotated[str, Field(pattern="^[0-9a-f]{32}$")]
Seed = Annotated[StrictInt, Field(ge=0, lt=2**32)]
Steps = Annotated[StrictInt, Field(ge=1, le=MAX_STEPS)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RunInput(Contract):
    scenario_id: Scenario
    seed: Seed


class InvestigationInput(Contract):
    policy_id: Literal["triage-v1"] = "triage-v1"
    max_steps: Steps = MAX_STEPS


class ApprovalInput(Contract):
    job_id: Identifier
    decision: Decision


class Lifecycle(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    CANCELLED = "cancelled"
    FAILED = "failed"


class Problem(Contract):
    code: str
    message: str
    request_id: Identifier
    retryable: bool


class ErrorBody(Contract):
    error: Problem


class Access(Contract):
    token: str
    idle_seconds: int


class Health(Contract):
    status: Literal["ok", "ready"]
    version: str


class Sample(Contract):
    service: str
    tick: int
    mean_ms: float
    peak_ms: float
    error_rate: float
    alert: bool


class Incident(Contract):
    incident_id: Identifier
    run_id: Identifier
    opened_tick: int
    affected_services: tuple[str, ...]
    status: Literal["open"] = "open"


class Page(Contract):
    items: tuple[Incident, ...]
    next_cursor: Identifier | None


class RunStatus(Contract):
    run_id: Identifier
    status: Lifecycle
    error: str | None = None
    replay_id: Identifier | None = None
    incident: Incident | None = None
    timeline: tuple[Sample, ...] = ()
    dependencies: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    window_seconds: int | None = None


class Evidence(Contract):
    schema_id: str = Field(alias="schema")
    id: Identifier
    run_id: Identifier
    trace_id: Identifier
    timestamp: datetime
    service_id: str
    kind: Kind
    source: str
    payload: dict[str, str | float]


class Finding(Contract):
    run_id: Identifier
    investigation_id: Identifier
    status: Literal["complete", "partial", "abstained"]
    reason: str
    alerts: tuple[Episode, ...]
    hypotheses: tuple[Hypothesis, ...]
    evidence: tuple[Evidence, ...]
    runbooks: tuple[Passage, ...]
    audit: tuple[Audit, ...]
    proposal: Proposal | None
    schema_id: str = Field(alias="schema")
    policy: str
    detector: str
    corpus: str
    uncertainty: str


class Simulation(Contract):
    rejected_trace_ids: tuple[Identifier, ...]
    failed_calls_avoided: int
    successful_calls_lost: int


class Receipt(Contract):
    action_id: Identifier
    action: Literal["simulate-open-circuit-v1"]
    service: str
    run_id: Identifier
    tick: int
    decision: Decision
    actor: str
    decided_at: datetime
    simulation: Simulation | None


class InvestigationStatus(Contract):
    job_id: Identifier
    incident_id: Identifier
    status: Lifecycle
    error: str | None = None
    report: Finding | None = None
    receipt: Receipt | None = None
