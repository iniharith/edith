# Memory model

EDITH separates working state from persistent records. Semantic facts require provenance, confidence, freshness, contradiction tracking, and review status. Episodes record actions and outcomes; skills are promoted only from reviewed successful experiences; preferences are user-originated; experiments retain hypothesis, plan, measurements, and review. The local JSONL store supports search, correction events, and tombstone deletion. Normal runtime never changes model weights.
