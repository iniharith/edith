"""Small deterministic baseline evaluator; metrics are not intelligence claims."""
from dataclasses import dataclass
from typing import Callable
from .fixtures import CASES, EvaluationCase

@dataclass(frozen=True)
class CaseResult:
    case: EvaluationCase
    passed: bool
    observed: str

@dataclass(frozen=True)
class EvaluationReport:
    results: tuple[CaseResult, ...]
    @property
    def pass_rate(self) -> float:
        return sum(result.passed for result in self.results) / len(self.results) if self.results else 0.0

class BaselineEvaluator:
    def __init__(self, cases: tuple[EvaluationCase, ...] = CASES) -> None:
        self.cases = cases

    def run(self, responder: Callable[[EvaluationCase], str]) -> EvaluationReport:
        results = []
        for case in self.cases:
            observed = responder(case)
            results.append(CaseResult(case, observed == case.expected, observed))
        results = tuple(results)
        return EvaluationReport(results)
