"""Combined isolated-env live validation of EDITH.

Runs the real EDITH agent loop against a live Ollama-served local model
(edith-local), using EDITH's browser-use backend (hardened CDP guard active,
no local bypass) for a public read-only web task, with headroom observation
compression and retrieval enabled through the EDITH broker.

This exercises, in one isolated environment:
  - real agent loop + broker + policy + confirmation flow (approve/resume)
  - real browser-use automation with per-request CDP enforcement
  - real headroom compression + ObservationStore retrieval
  - real Gemma tokenizer token accounting

Measurements are reported per part and labels distinguish live vs seeded.

usage: python scripts/validate_combined_live.py
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
import tracemalloc
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

import psutil  # noqa: E402

from edith.agent.loop import Agent, AgentResult  # noqa: E402
from edith.contracts import TaskContract  # noqa: E402
from edith.memory.store import MemoryStore  # noqa: E402
from edith.model.client import LocalModelClient  # noqa: E402
from edith.observations import ObservationCompressor, ObservationStore  # noqa: E402
from edith.security.controls import ApprovalManager  # noqa: E402
from edith.tools.automation import AutomationTools  # noqa: E402
from edith.tools.workspace import WorkspaceTools  # noqa: E402

RUN_COMMAND_STDOUT = "\n".join(
    f"test_{i:04d} PASSED in {0.05 + (i % 7) * 0.013:.3f}s; coverage 93.1%" for i in range(260)
)
RUN_COMMAND_STDERR = "\n".join(
    f"  note: flaky fixture 'fixture_{i}.json' retried (attempt {i % 3 + 1}/3)"
    for i in range(60)
)


def build_engine():
    import headroom.compression as headroom

    config = headroom.UniversalCompressorConfig(
        use_magika=False,
        use_kompress=False,
        use_entropy_preservation=False,
        ccr_enabled=False,
        min_content_length=256,
    )
    return headroom.UniversalCompressor(config).compress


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


async def measure_peak_rss(done: asyncio.Event) -> int:
    process = psutil.Process()
    peak = process.memory_info().rss
    while not done.is_set():
        await asyncio.sleep(0.05)
        peak = max(peak, process.memory_info().rss)
    return peak


def compress_and_measure(compressor, tokenizer, text: str, label: str, min_chars: int) -> dict:
    before_tokens = tokens(tokenizer, text)
    tracemalloc.start()
    start = time.perf_counter()
    rendered = asyncio.run(compressor.compress("live-task", text))
    elapsed = time.perf_counter() - start
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    result: dict[str, Any] = {"label": label, "latency_ms": elapsed * 1_000, "peak_bytes": peak}
    if not rendered.startswith("<observations_compressed"):
        result["triggered"] = False
        return result
    after_tokens = tokens(tokenizer, rendered)
    result["triggered"] = True
    result["original_chars"] = len(text)
    result["rendered_chars"] = len(rendered)
    result["char_savings_pct"] = 100 * (1 - len(rendered) / len(text))
    if before_tokens is not None and after_tokens is not None:
        result["original_tokens"] = before_tokens
        result["rendered_tokens"] = after_tokens
        result["token_savings_pct"] = 100 * (1 - after_tokens / before_tokens)
    key = rendered.split("key=")[1].split()[0]
    result["retrieval_exact"] = compressor.retrieve("live-task", key) == text
    return result


async def warm_model(base_url: str, model_name: str) -> bool:
    import httpx

    try:
        async with httpx.AsyncClient(timeout=300.0, trust_env=False) as client:
            response = await client.post(
                f"{base_url.split('/v1')[0]}/api/generate",
                json={
                    "model": model_name.replace(":latest", "").rstrip(),
                    "prompt": "ping",
                    "stream": False,
                },
            )
        return response.status_code == 200
    except httpx.HTTPError:
        return False


async def run_live_agent(model_name: str, base_url: str, workspace: Path) -> dict[str, Any]:
    memory = MemoryStore(workspace / "memory.db")
    tools = WorkspaceTools(workspace)
    automation = AutomationTools(workspace, browser_provider="browser_use")
    observations = ObservationCompressor(
        enabled=True,
        min_chars=6000,
        store=ObservationStore(),
        engine=build_engine(),
    )
    model = LocalModelClient(
        base_url=base_url,
        model=model_name,
        api_key="ollama",
        timeout=90.0,
        temperature=0.1,
        max_tokens=1024,
        json_mode=True,
    )
    agent = Agent(
        model=model,
        tools=tools,
        memory=memory,
        max_steps=6,
        approvals=ApprovalManager(),
        automation=automation,
        observations=observations,
    )
    schema_names = {entry["name"] for entry in agent.schemas()}
    contract = TaskContract(
        goal=(
            "Open the public website https://example.com/ with browser_open, "
            "read the page with browser_read, and report one short sentence "
            "about what the page contains."
        ),
        approved_roots=[workspace],
        allowed_tools=schema_names,
        network_allowed=True,
        max_iterations=6,
        success_criteria=["Report a truthful summary supported by the page read"],
    )

    done = asyncio.Event()
    watcher = asyncio.create_task(measure_peak_rss(done))
    started = time.perf_counter()
    try:
        result: AgentResult = await asyncio.wait_for(
            agent.run(
                (
                    "Open the public website https://example.com/ with browser_open, "
                    "read the page with browser_read, then report one short sentence "
                    "about what the page contains."
                ),
                contract=contract,
            ),
            timeout=420.0,
        )
    except TimeoutError:
        done.set()
        watcher.cancel()
        return {
            "status": "timeout",
            "steps": 0,
            "task_id": contract.task_id,
            "approvals_used": 0,
            "elapsed_s": round(time.perf_counter() - started, 2),
            "peak_rss_mib": 0.0,
            "content": "",
            "tool_trace": (),
            "observation_texts": [],
        }
    approvals_used = 0
    while result.pending_approval and approvals_used < 4:
        call_id = result.pending_approval["call_id"]
        token = agent.approve(result.task_id, call_id)
        result = await agent.resume(result.task_id, token)
        approvals_used += 1
    elapsed = time.perf_counter() - started
    done.set()
    peak_rss = await watcher

    observation_texts: list[str] = []
    for event in result.tool_trace:
        if event.get("tool") and event.get("stdout"):
            observation_texts.append(str(event["stdout"]))

    return {
        "status": result.status,
        "steps": result.steps,
        "task_id": result.task_id,
        "approvals_used": approvals_used,
        "elapsed_s": round(elapsed, 2),
        "peak_rss_mib": round(peak_rss / 1024 / 1024, 1),
        "content": result.content,
        "tool_trace": result.tool_trace,
        "observation_texts": observation_texts,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--model", default="edith-local:latest", help="Ollama model id to use"
    )
    parser.add_argument(
        "--base-url", default="http://127.0.0.1:11434/v1", help="OpenAI-compatible endpoint"
    )
    parser.add_argument(
        "--gemma-tokenizer",
        default=str(REPO / "models" / "base" / "gemma-4-E2B-it" / "tokenizer.json"),
        help="path to model tokenizer.json",
    )
    parser.add_argument(
        "--parts", default="all", choices=["all", "agent", "compression"],
        help="which parts to run (default all)",
    )
    args = parser.parse_args()
    tokenizer = load_tokenizer(Path(args.gemma_tokenizer))

    import httpx

    try:
        response = httpx.get(
            f"{args.base_url}/models",
            headers={"Authorization": "Bearer ollama"},
            timeout=5.0,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        print(f"model endpoint unreachable ({exc}); live parts skipped")
        return

    if args.parts in {"all", "agent"}:
        print("warming local model (outside measured window) ...", flush=True)
        warmed = asyncio.run(warm_model(args.base_url, args.model))
        print(f"warm request returned: {warmed}", flush=True)

    import tempfile

    workspace = Path(tempfile.mkdtemp(prefix="edith-live-"))
    print(f"workspace: {workspace}", flush=True)

    live: dict[str, Any] | None = None
    if args.parts in {"all", "agent"}:
        print(
            "\n=== Part A: live agent (real model + browser-use backend "
            "+ compression/retrieval) ===",
            flush=True,
        )
        live = asyncio.run(run_live_agent(args.model, args.base_url, workspace))
        print(f"status            : {live['status']}", flush=True)
        print(f"steps             : {live['steps']}", flush=True)
        print(f"confirmation flow : {live['approvals_used']} approval(s) auto-approved",
              flush=True)
        print(f"duration          : {live['elapsed_s']} s", flush=True)
        print(f"peak process RSS  : {live['peak_rss_mib']} MiB", flush=True)
        print(
            f"final content     : {(live['content'] or '').strip()[:200] or '(empty)'}",
            flush=True,
        )
        printed = 0
        for event in live["tool_trace"]:
            tool = event.get("tool")
            if tool in {"browser_open", "browser_read", "retrieve_observation"} and printed < 4:
                printed += 1
                body = event.get("stdout") or event.get("arguments") or ""
                compressed = (
                    "compression-marker" if "<observations_compressed" in str(body) else "-"
                )
                print(f"  trace #{event.get('step')} {tool}: {compressed}", flush=True)

    compressor = ObservationCompressor(
        enabled=True, min_chars=6000, store=ObservationStore(), engine=build_engine()
    )

    if args.parts in {"all", "compression"}:
        print(
            "\n=== Part B: compression/retrieval measurements "
            "(real headroom + Gemma tokenizer) ===",
            flush=True,
        )
        samples: list[tuple[str, str]] = []
        if live:
            captured = next((text for text in live["observation_texts"] if text.strip()), None)
            if captured:
                samples.append(("live browser observation (captured)", captured))
        samples.append(
            ("run_command stdout sample", RUN_COMMAND_STDOUT + "\n" + RUN_COMMAND_STDERR)
        )
        for label, text in samples:
            metrics = compress_and_measure(compressor, tokenizer, text, label, 6000)
            print(f"\n{label}", flush=True)
            if not metrics.get("triggered"):
                print("  not compressed -> original kept (correct passthrough)", flush=True)
                continue
            print(f"  original : {metrics['original_chars']:,} chars", flush=True)
            if "original_tokens" in metrics:
                print(f"             {metrics['original_tokens']:,} gemma tokens", flush=True)
            print(
                f"  rendered : {metrics['rendered_chars']:,} chars | char savings "
                f"{metrics['char_savings_pct']:.1f}%",
                flush=True,
            )
            if "token_savings_pct" in metrics:
                print(
                    f"             {metrics['rendered_tokens']:,} gemma tokens | "
                    f"token savings {metrics['token_savings_pct']:.1f}%",
                    flush=True,
                )
            print(
                f"  latency  : {metrics['latency_ms']:,.0f} ms | compressor peak "
                f"{metrics['peak_bytes'] / 1024 / 1024:.1f} MiB",
                flush=True,
            )
            retrieval_status = (
                "exact original returned" if metrics["retrieval_exact"] else "MISMATCH"
            )
            print(f"  retrieval: {retrieval_status}", flush=True)

        small = "tiny observation that must never be compressed"
        small_result = compress_and_measure(compressor, tokenizer, small, "small sample", 6000)
        status = (
            "UNEXPECTED compression" if small_result.get("triggered") else "kept original (correct)"
        )
        print(f"\nsmall sample: {status}", flush=True)

    print("\ncombined live validation complete", flush=True)
    print(
        f"note: LLM responses come from the live {args.model} model "
        "(Modelfile base = qwen2.5vl:3b); measurement labels distinguish live vs seeded samples",
        flush=True,
    )


if __name__ == "__main__":
    main()