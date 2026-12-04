from collections import defaultdict, deque
from pydantic import BaseModel
from src.policy import DriftPolicy


class CircuitBreakerAlert(BaseModel):
    agent_version: str
    window_size: int
    observed_violation_rate: float
    threshold: float
    recommended_action: str


class DriftMonitor:
    """Sliding-window per-version violation rate monitor with circuit-breaker alerts."""

    def __init__(self, policy: DriftPolicy) -> None:
        self.window_size = policy.window_size
        self.threshold = policy.violation_rate_threshold
        self._windows: dict[str, deque[int]] = defaultdict(
            lambda: deque(maxlen=self.window_size)
        )
        self._tripped_versions: set[str] = set()
        self.alerts: list[CircuitBreakerAlert] = []

    def record(self, agent_version: str, violated: bool) -> CircuitBreakerAlert | None:
        window = self._windows[agent_version]
        window.append(1 if violated else 0)

        if len(window) < self.window_size:
            return None

        rate = sum(window) / len(window)
        if rate > self.threshold and agent_version not in self._tripped_versions:
            self._tripped_versions.add(agent_version)
            alert = CircuitBreakerAlert(
                agent_version=agent_version,
                window_size=self.window_size,
                observed_violation_rate=round(rate, 4),
                threshold=self.threshold,
                recommended_action=f"ROLLBACK {agent_version} immediately; violation rate {rate:.1%} > {self.threshold:.1%}.",
            )
            self.alerts.append(alert)
            return alert
        return None