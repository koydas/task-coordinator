"""Provider-neutral reservation inputs and deterministic ordering."""
from dataclasses import dataclass
import hashlib
import json


@dataclass(frozen=True)
class Candidate:
    source: str
    work_item: str
    target: str
    rule: str
    action: str
    activation: str
    priority: int = 0

    @property
    def key(self) -> str:
        """Logical operation identity; priority does not change activation."""
        value = [self.source, self.work_item, self.target, self.rule, self.action, self.activation]
        return hashlib.sha256(json.dumps(value, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class Limits:
    max_active: int = 3
    max_per_target: int = 1
    max_attempts: int = 3
    lease_seconds: int = 300

    def __post_init__(self) -> None:
        for value in (self.max_active, self.max_per_target, self.max_attempts, self.lease_seconds):
            if type(value) is not int or value <= 0:
                raise ValueError("Scheduling limits must be positive integers")


@dataclass(frozen=True)
class Decision:
    source: str
    work_item: str
    target: str
    action: str | None
    reason: str
    state: str = "skipped"
    attempt_id: int | None = None
    attempt_number: int | None = None
