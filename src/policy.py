from pathlib import Path
import yaml
from pydantic import BaseModel


class CallingWindowPolicy(BaseModel):
    timezone: str
    start_time: str
    end_time: str
    allow_with_explicit_consent: bool


class TraiPolicy(BaseModel):
    required_cli_prefix: str


class FrequencyCapPolicy(BaseModel):
    max_daily_calls_per_borrower: int


class DriftPolicy(BaseModel):
    window_size: int
    violation_rate_threshold: float


class PolicyConfig(BaseModel):
    policy_version: str
    calling_window: CallingWindowPolicy
    trai: TraiPolicy
    frequency_caps: FrequencyCapPolicy
    drift: DriftPolicy


def load_policy(path: str | Path = "policies.yaml") -> PolicyConfig:
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return PolicyConfig(**data)