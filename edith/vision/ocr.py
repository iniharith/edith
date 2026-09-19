"""OCR adapter contract with deterministic text passthrough fallback."""
class OcrAdapter:
    def extract(self, image: bytes) -> str:
        return "" if not image else "[ocr adapter not configured]"
