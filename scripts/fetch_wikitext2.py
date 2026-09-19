"""Fetch the CC BY-SA/GFDL WikiText-2 development corpus with provenance."""
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen
import pyarrow.parquet as parquet

EXPECTED = ("wiki.train.raw", "wiki.valid.raw", "wiki.test.raw")
BASE_URL = "https://huggingface.co/datasets/Salesforce/wikitext/resolve/main/wikitext-2-raw-v1"
REMOTE = {"wiki.train.raw": "train-00000-of-00001.parquet", "wiki.valid.raw": "validation-00000-of-00001.parquet",
          "wiki.test.raw": "test-00000-of-00001.parquet"}

def main() -> None:
    output = Path("outputs/datasets/wikitext-2"); output.mkdir(parents=True, exist_ok=True)
    extracted, source_hashes = [], {}
    for filename, remote_name in REMOTE.items():
        parquet_path = output / remote_name
        if not parquet_path.exists():
            request = Request(f"{BASE_URL}/{remote_name}?download=true", headers={"User-Agent": "EDITH-dataset-fetcher/0.1"})
            with urlopen(request, timeout=120) as response, parquet_path.open("wb") as stream:
                while chunk := response.read(1024 * 1024): stream.write(chunk)
        source_hashes[remote_name] = hashlib.sha256(parquet_path.read_bytes()).hexdigest()
        texts = parquet.read_table(parquet_path, columns=["text"])["text"].to_pylist()
        target = output / filename; target.write_text("\n".join(texts), encoding="utf-8"); extracted.append(str(target))
    manifest = {"name": "WikiText-2 raw v1", "source_url": BASE_URL,
                "source_project": "Salesforce WikiText", "license": "CC BY-SA 3.0 and GFDL",
                "license_status": "licensed", "source_sha256": source_hashes,
                "files": extracted, "review_note": "Attribution, ShareAlike, and GFDL obligations apply."}
    manifest_path = output / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(manifest_path)

if __name__ == "__main__": main()
