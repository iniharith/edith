"""Permission-gated experiment workflow using the conservative sandbox."""
from dataclasses import dataclass
from typing import Callable
from edith.experiments.records import ExperimentRecord
from edith.tools.sandbox import SandboxRunner, SandboxResult

@dataclass(frozen=True)
class ExperimentResult:
    experiment: ExperimentRecord
    executed: bool
    sandbox: SandboxResult | None = None
    error: str = ""

class ExperimentRunner:
    def __init__(self, sandbox: SandboxRunner) -> None:
        self.sandbox = sandbox

    def run(self, experiment: ExperimentRecord, command: list[str], approved: bool = False) -> ExperimentResult:
        if experiment.permission != "sandbox":
            return ExperimentResult(experiment, False, error="experiment permission must be sandbox")
        if not approved:
            return ExperimentResult(experiment, False, error="explicit experiment approval required")
        result = self.sandbox.run(command)
        experiment.observations.append(result.stdout or result.stderr or result.error)
        experiment.measurements["return_code"] = result.return_code
        return ExperimentResult(experiment, True, result)

    def review(self, experiment: ExperimentRecord, conclusion: str) -> ExperimentRecord:
        experiment.conclusion = conclusion
        experiment.reviewed = True
        return experiment
