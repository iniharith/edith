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

    def compare_claims(self, claim: str, evidence: list[dict]) -> VerificationResult:
        if not evidence:
            return VerificationResult(claim, False, 0.0, ("no evidence supplied",))
        normalized = {str(item.get("claim", "")).strip().lower() for item in evidence}
        contradictions = tuple(sorted(value for value in normalized if value and value != claim.strip().lower()))
        confidence = min(1.0, 0.4 + 0.2 * len(evidence) - 0.2 * len(contradictions))
        return VerificationResult(claim, not contradictions, max(0.0, confidence),
                                  reasons=("sources agree" if not contradictions else "sources conflict",),
                                  citations=tuple(evidence), contradictions=contradictions)
