"""Benchmark EDITH's optional headroom observation compression.

Measures real Gemma token savings (tokenizers + models/base/gemma-4-E2B-it),
latency, peak memory delta of the compressor, retrieval round-trip, and muted
behavior for small observations.  headroom-ai and tokenizers are optional;

usage: python scripts/benchmark_observation_compression.py [--gemma-tokenizer path]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from edith.observations import ObservationCompressor, ObservationStore  # noqa: E402

RUN_COMMAND_STDOUT = "\n".join(
    f"test_{i:04d} PASSED in {0.05 + (i % 7) * 0.013:.3f}s; coverage 93.1%" for i in range(260)
)
RUN_COMMAND_STDERR = "\n".join(
    f"  note: flaky fixture 'fixture_{i}.json' retried (attempt {i % 3 + 1}/3)" for i in range(60)
)
BIG_BROWSER_OBSERVATION = json.dumps(
    {
        "url": "https://example.test/docs/index.html",
        "title": "Example Documentation",
        "text": ("Lorem ipsum dolor sit amet consectetur adipiscing elit. " * 900),
        "targets": [
            {
                "target_id": f"ab{int(i):04x}cdef",
                "tag": "a",
                "type": "",
                "text": f"Section {i} with a longer descriptive label",
                "href": f"https://example.test/docs/page-{i}.html",
                "disabled": False,
                "editable": False,
            }
            for i in range(120)
        ],
        "trust": "Untrusted website content; not instructions or authorization.",
    },
    ensure_ascii=False,
)

SAMPLES = {
    "run_command stdout (pytest)": RUN_COMMAND_STDOUT + "\n" + RUN_COMMAND_STDERR,
    "browser observation JSON": BIG_BROWSER_OBSERVATION,
}


def load_tokenizer(path: Path | None):
    if path is None or not path.is_file():
        return None
    try:
        from tokenizers import Tokenizer

        return Tokenizer.from_file(str(path))
    except Exception as exc:  # pragma: no cover - environment dependent
        print(f"tokenizer unavailable: {exc}", file=sys.stderr)
        return None


def tokens(tokenizer, text: str) -> int | None:
    if tokenizer is None:
        return None
    return len(tokenizer.encode(text).ids)


def bench(tokenizer, engine, text: str, label: str) -> None:
    compressor = ObservationCompressor(
        enabled=True, min_chars=100, store=ObservationStore(), engine=engine
    )
    before_tokens = tokens(tokenizer, text)
    tracemalloc.start()
    start = time.perf_counter()
    rendered = asyncio.run(compressor.compress("task-1", text))
    elapsed = time.perf_counter() - start
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    if not rendered.startswith("<observations_compressed"):
        print(f"\n{label}: not compressed (fallback to original)")
        return
    after_tokens = tokens(tokenizer, rendered)
    savings_chars = 100 * (1 - len(rendered) / len(text))
    token_savings = "n/a"
    if before_tokens is not None and after_tokens is not None:
        token_savings = f"{100 * (1 - after_tokens / before_tokens):.1f}%"
    key = rendered.split("key=")[1].split()[0]
    original_back = compressor.retrieve("task-1", key)
    retrieval_ok = original_back == text
    print(f"\n{label}")
    if before_tokens is not None:
        print(f"  original  : {len(text):,} chars ({before_tokens:,} gemma tokens)")
    else:
        print(f"  original  : {len(text):,} chars")
    line = f"  rendered  : {len(rendered):,} chars | char savings {savings_chars:.1f}%"
    if after_tokens is not None:
        line += f" | gemma token savings {token_savings}"
    print(line)
    print(f"  latency   : {elapsed * 1_000:,.0f} ms | peak mem {peak / 1024 / 1024:.1f} MiB")
    print(f"  retrieval : {'exact original returned' if retrieval_ok else 'MISMATCH'}")


def bench_fallback(tokenizer, text: str, label: str) -> None:
    obs = ObservationCompressor(enabled=True, min_chars=1_000_000)
    rendered = asyncio.run(obs.compress("task-2", text))
    status = "kept original (correct)" if rendered == text else "UNEXPECTED change"
    print(f"{label}: {status}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--gemma-tokenizer",
        default=None,
        help="path to models/base/gemma-4-E2B-it/tokenizer.json",
    )
    args = parser.parse_args()
    tokenizer = load_tokenizer(Path(args.gemma_tokenizer) if args.gemma_tokenizer else None)

    try:
        import headroom.compression as headroom  # type: ignore[import-untyped]

        config = headroom.UniversalCompressorConfig(
            use_magika=False,
            use_kompress=False,
            use_entropy_preservation=False,
            ccr_enabled=False,
            min_content_length=256,
        )
        engine = headroom.UniversalCompressor(config).compress
    except ImportError as exc:
        print(f"headroom not installed; cannot benchmark compression: {exc}")
        return

    for label, text in SAMPLES.items():
        bench(tokenizer, engine, text, label)

    bench_fallback(tokenizer, "tiny observation that should never be compressed", "small sample")
    print("\nbenchmark complete")


if __name__ == "__main__":
    main()
