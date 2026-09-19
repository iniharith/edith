from dataclasses import dataclass

@dataclass(frozen=True)
class EmotionState:
    warmth: float = 0.5
    confidence: float = 0.5
    concern: float = 0.0
    curiosity: float = 0.5
    excitement: float = 0.0
    calmness: float = 0.7
    uncertainty: float = 0.0
    humor_allowed: bool = True

def choose_tone(*, distress: bool = False, emergency: bool = False, uncertain: bool = False) -> EmotionState:
    if distress or emergency:
        return EmotionState(warmth=0.8, confidence=0.4, concern=0.9, calmness=0.9, humor_allowed=False)
    if uncertain:
        return EmotionState(confidence=0.3, uncertainty=0.8, curiosity=0.7, humor_allowed=False)
    return EmotionState()
