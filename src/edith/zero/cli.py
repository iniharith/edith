from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from edith.zero.config import ZeroConfig
from edith.zero.corpus import build_corpus
from edith.zero.train import train


def main() -> None:
    parser = argparse.ArgumentParser(description="EDITH Zero from-scratch prototype")
    subparsers = parser.add_subparsers(dest="command", required=True)
    corpus = subparsers.add_parser("prepare-corpus")
    corpus.add_argument("--dataset", type=Path, required=True)
    corpus.add_argument("--output", type=Path, required=True)
    corpus.add_argument("--version", required=True)
    dry_run = subparsers.add_parser("train-dry-run")
    dry_run.add_argument("--corpus", type=Path, required=True)
    dry_run.add_argument("--output", type=Path, required=True)
    train_parser = subparsers.add_parser("train")
    train_parser.add_argument("--corpus", type=Path, required=True)
    train_parser.add_argument("--output", type=Path, required=True)
    train_parser.add_argument("--epochs", type=int, default=10)
    args = parser.parse_args()

    if args.command == "prepare-corpus":
        print(json.dumps(build_corpus(args.dataset, args.output, args.version), indent=2))
        return
    if args.command == "train":
        print(json.dumps(train(args.corpus, args.output, epochs=args.epochs), indent=2))
        return
    manifest = args.corpus / "manifest.json"
    if not manifest.exists():
        raise SystemExit("EDITH Zero corpus manifest is missing")
    payload = {
        "model": "edith",
        "configuration": asdict(ZeroConfig()),
        "corpus": str(args.corpus),
        "output": str(args.output),
        "from_scratch": True,
        "base_model": None,
        "dry_run": True,
        "limitation": (
            "Prototype configuration only; training requires optional PyTorch and a larger corpus."
        ),
    }
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
