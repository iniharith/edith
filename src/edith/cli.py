from __future__ import annotations

import argparse
import asyncio
import uuid
from pathlib import Path

from edith.agent import Agent, AgentResult
from edith.config import Settings
from edith.contracts import TaskContract
from edith.runtime import approved_workspace, build_agent
from edith.tools import ToolError


async def _resolve_interactively(agent: Agent, result: AgentResult) -> AgentResult:
    while result.status in {"waiting_approval", "waiting_input"}:
        if result.status == "waiting_input":
            answer = input(f"EDITH needs clarification: {result.content}\nYou> ").strip()
            if not answer:
                return agent.cancel(result.task_id)
            result = await agent.provide_input(result.task_id, answer)
            continue
        pending = result.pending_approval or {}
        print(f"Permission requested / Keizinan diminta: {pending}")
        approval_input = input(
            "Approve this exact action? / Luluskan tindakan tepat ini? [y/ya/N] "
        )
        approved = approval_input.strip().lower() in {"y", "ya"}
        if not approved:
            return agent.cancel(result.task_id)
        token = agent.approve(result.task_id, str(pending["call_id"]))
        result = await agent.resume(result.task_id, token)
    return result


async def _chat(
    settings: Settings,
    workspace: Path,
    prompt: str | None,
    images: list[str],
    retain_memory: bool,
    learn: bool = True,
    allow_network: bool = False,
    allow_computer: bool = False,
) -> int:
    agent = build_agent(settings, workspace)
    conversation_id = str(uuid.uuid4())

    def contract(goal: str) -> TaskContract:
        available = {
            schema["name"]
            for schema in agent.schemas()
            if (not schema["name"].startswith("browser_") or allow_network)
            and (not schema["name"].startswith("desktop_") or allow_computer)
        }
        return TaskContract(
            goal=goal,
            approved_roots=[workspace],
            allowed_tools=available,
            network_allowed=settings.automation_enabled and allow_network,
            computer_control_allowed=settings.automation_enabled and allow_computer,
            max_iterations=settings.max_agent_steps,
        )

    if prompt:
        result = await agent.run(
            prompt,
            images,
            contract=contract(prompt),
            retain_memory=retain_memory,
            conversation_id=conversation_id,
            learn=learn and retain_memory,
        )
        print(result.content)
        if result.changed_files:
            print(f"Changed files: {', '.join(result.changed_files)}")
        if result.verification_evidence:
            print(f"Verification: {'; '.join(result.verification_evidence)}")
        if result.pending_approval:
            print(f"Pending approval: {result.pending_approval}")
            print(f"Task ID: {result.task_id}")
        return 0
    print("EDITH local coding assistant. Type /quit to exit.")
    print(f"Workspace: {workspace}")
    while True:
        try:
            message = input("You> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if message.lower() in {"/quit", "/exit"}:
            return 0
        if not message:
            continue
        result = await agent.run(
            message,
            contract=contract(message),
            retain_memory=retain_memory,
            conversation_id=conversation_id,
            learn=learn and retain_memory,
        )
        result = await _resolve_interactively(agent, result)
        print(f"EDITH> {result.content}")
        if result.changed_files:
            print(f"Changed files: {', '.join(result.changed_files)}")
        if result.verification_evidence:
            print(f"Verification: {'; '.join(result.verification_evidence)}")
        if result.tool_trace:
            names = ", ".join(str(event["tool"]) for event in result.tool_trace)
            print(f"Tools: {names}")


def main() -> None:
    parser = argparse.ArgumentParser(description="EDITH local coding assistant")
    parser.add_argument("prompt", nargs="?", help="one-shot request")
    parser.add_argument("--workspace", default=str(Path.cwd()), help="approved workspace")
    parser.add_argument(
        "--image", action="append", default=[], help="workspace-relative PNG/JPEG/WebP path"
    )
    parser.add_argument(
        "--no-memory",
        action="store_true",
        help="disable interaction and personal memory lookup/storage for this session",
    )
    parser.add_argument("--no-learning", action="store_true", help="disable saved task lessons")
    parser.add_argument("--web", action="store_true", help="allow browser tools for this session")
    parser.add_argument("--computer", action="store_true", help="allow supported Windows app tools")
    args = parser.parse_args()
    settings = Settings.from_env()
    try:
        workspace = approved_workspace(args.workspace, settings.allowed_workspaces)
    except ToolError as exc:
        parser.error(str(exc))
    if args.image and not args.prompt:
        parser.error("--image currently requires a one-shot prompt")
    raise SystemExit(
        asyncio.run(
            _chat(
                settings,
                workspace,
                args.prompt,
                args.image,
                not args.no_memory,
                not args.no_learning,
                args.web,
                args.computer,
            )
        )
    )


if __name__ == "__main__":
    main()
