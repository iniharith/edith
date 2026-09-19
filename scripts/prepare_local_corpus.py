"""Prepare a development corpus from repository-owned documentation."""
import argparse
import hashlib
import json
from pathlib import Path
from training.data_pipeline import prepare_records

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="docs")
    parser.add_argument("--output", default="outputs/dev-corpus.txt")
    parser.add_argument("--manifest", default="outputs/dev-manifest.json")
    args = parser.parse_args()
    source = Path(args.input).resolve()
    files = sorted(source.rglob("*.md"))
    if not files:
        raise SystemExit("no Markdown corpus files found")
    records = prepare_records([path.read_text(encoding="utf-8") for path in files])
    target = Path(args.output); target.parent.mkdir(parents=True, exist_ok=True)
    payload = "\n\n".join(record.text for record in records)
    target.write_text(payload, encoding="utf-8")
    manifest = {"name": "edith-repository-docs", "license_status": "owned",
                "sources": [str(path.relative_to(Path.cwd())) for path in files],
                "content_hash": "sha256:" + hashlib.sha256(payload.encode()).hexdigest(),
                "records": len(records)}
    manifest_path = Path(args.manifest); manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"corpus": str(target), "manifest": str(manifest_path), "records": len(records)}))

if __name__ == "__main__": main()
