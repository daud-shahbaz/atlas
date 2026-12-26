"""Validated immutable configuration, independent of a robot's progress."""
from dataclasses import dataclass, replace
from .core import SCENARIOS, ALGORITHMS
from .optimize import OPTIMIZERS


@dataclass(frozen=True)
class Settings:
    scenario: str = "standard"
    algorithm: str = "A*"
    optimizer: str = "Hill climbing"
    speed: int = 6
    seed: int = 42

    def __post_init__(self):
        if self.scenario not in (*SCENARIOS, "custom"):
            raise ValueError("Unknown warehouse layout.")
        if self.algorithm not in ALGORITHMS:
            raise ValueError("Unknown search algorithm.")
        if self.optimizer not in OPTIMIZERS:
            raise ValueError("Unknown optimizer.")
        if type(self.speed) is not int or not 1 <= self.speed <= 20:
            raise ValueError("Speed must be an integer between 1 and 20.")
        if type(self.seed) is not int or not 0 <= self.seed <= 2**32 - 1:
            raise ValueError("Expected a 32-bit unsigned seed.")

    def updated(self, changes, *, resetting=False):
        allowed = {"scenario", "algorithm", "optimizer", "speed"}
        if resetting:
            allowed.add("seed")
        if changes.keys() - allowed:
            raise ValueError("Unsupported setting.")
        return replace(self, **changes)
