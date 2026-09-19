from dataclasses import dataclass, field

@dataclass(frozen=True)
class VerificationResult:
    subject: str
    verified: bool
    confidence: float
    reasons: tuple[str, ...] = ()
    citations: tuple[dict, ...] = ()
    contradictions: tuple[str, ...] = ()

class Verifier:
    def verify_claim(self, claim: str, citations: list[dict]) -> VerificationResult:
        if not citations:
            return VerificationResult(claim, False, 0.0, ("no citations supplied",))
        return VerificationResult(claim, True, min(1.0, 0.5 + 0.1 * len(citations)), citations=tuple(citations))
