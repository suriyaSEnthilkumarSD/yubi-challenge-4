from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator

_USER_ALIASES = {"user", "customer", "caller", "borrower", "client", "human"}
_AGENT_ALIASES = {"agent", "ai", "bot", "assistant", "system", "rep"}


class Severity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class Turn(BaseModel):
    turn_index: int
    speaker: Literal["agent", "user"]
    text: str
    timestamp_ms: int = 0
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("speaker", mode="before")
    @classmethod
    def normalise_speaker(cls, v: Any) -> Any:
        val = str(v).strip().lower()
        if val in _USER_ALIASES:
            return "user"
        if val in _AGENT_ALIASES:
            return "agent"
        return val


class GroundingContext(BaseModel):
    due_amount_inr: float | None = None
    max_waiver_inr: float = 0.0
    quoted_yield_pct: float | None = None


class CallRecord(BaseModel):
    call_id: str
    borrower_id: str
    caller_cli: str = "1600123456"
    timestamp_utc: datetime
    after_hours_consent: bool = False
    agent_version: str = "v1.0"
    call_type: str = "collections"
    grounding_context: GroundingContext = Field(default_factory=GroundingContext)
    turns: list[Turn] = Field(default_factory=list)

    @field_validator("timestamp_utc")
    @classmethod
    def ensure_utc(cls, v: datetime) -> datetime:
        return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v


class Violation(BaseModel):
    invariant_id: str
    regulatory_ref: str
    severity: Severity
    turn_index: int | None = None
    matched_span: str
    reason: str


class AuditVerdict(BaseModel):
    call_id: str
    policy_version: str
    passed: bool
    violations: list[Violation] = Field(default_factory=list)
    audit_hash: str = ""