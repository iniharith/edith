"""Legality and provenance manifest for EDITH training data."""
from dataclasses import dataclass, field
from pathlib import Path
import json

ALLOWED_LICENSE_STATUSES = {"public_domain", "licensed", "owned", "review_pending"}

@dataclass(frozen=True)
class DatasetEntry:
    name: str
    path: str
    license: str
    license_status: str
    source_url: str
    content_hash: str
    notes: str = ""

    def validate(self) -> None:
        if self.license_status not in ALLOWED_LICENSE_STATUSES:
            raise ValueError("dataset license status is not recognized")
        if self.license_status == "review_pending":
            raise ValueError("dataset requires license review before training")
        if not self.license or not self.source_url or not self.content_hash:
            raise ValueError("dataset requires license, source URL, and content hash")

@dataclass
class DatasetManifest:
    datasets: list[DatasetEntry] = field(default_factory=list)

    def validate(self) -> None:
        if not self.datasets:
            raise ValueError("manifest must contain at least one dataset")
        for dataset in self.datasets:
            dataset.validate()

    def save(self, path: str | Path) -> None:
        self.validate()
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"datasets": [entry.__dict__ for entry in self.datasets]}, indent=2), encoding="utf-8")
