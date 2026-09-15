from __future__ import annotations

import asyncio
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated, Any

import uvicorn
from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

from edith.agent import Agent, AgentResult
from edith.auth import load_or_create_token
from edith.config import Settings
from edith.contracts import TaskContract, TaskStatus
from edith.display_sync import DisplayActivity
from edith.hud import install_hud
from edith.learning import LessonStore
from edith.memory import WindowsDataProtector
from edith.model import LocalModelClient, VisionError
from edith.pairing import consume_pairing
from edith.pet import install_pet
from edith.phone_pairing import PhonePairing, lan_addresses
from edith.runtime import approved_workspace, build_agent, build_model
from edith.security import EmergencyStop
from edith.shared_chat import SharedChat
from edith.tools import ToolError


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=50_000)
    workspace: str
    images: list[str] = Field(default_factory=list, max_length=4)
    retain_memory: bool = True
    learn: bool = False
    allow_network: bool = False
    allow_computer: bool = False
    shared_display: bool = False
    conversation_id: str | None = Field(default=None, min_length=1, max_length=100)


class ChatResponse(BaseModel):
    content: str
    steps: int
    tool_trace: list[dict[str, Any]]
    task_id: str
    status: str
    pending_approval: dict[str, Any] | None = None
    changed_files: list[str] = Field(default_factory=list)
    verification_evidence: list[str] = Field(default_factory=list)
    conversation_id: str | None = None
    language: str = "en"


class TaskRequest(ChatRequest):
    allowed_tools: set[str] | None = None
    requires_confirmation: set[str] = Field(default_factory=set)
    max_iterations: int = Field(default=8, ge=1, le=16)
    success_criteria: list[str] = Field(default_factory=list, max_length=30)
    require_workspace_change: bool = False
    require_successful_command: bool = False
    require_file_verification: bool = False


class ApprovalRequest(BaseModel):
    call_id: str
    ttl_seconds: int = Field(default=300, ge=10, le=900)


class ResumeRequest(BaseModel):
    approval_token: str


class InputRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)


class PairRequest(BaseModel):
    code: str = Field(min_length=32, max_length=100)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    if settings.host not in {"127.0.0.1", "localhost", "::1"}:
        raise RuntimeError("EDITH currently permits loopback binding only")
    token = load_or_create_token(settings.data_dir)
    phone_pairing = PhonePairing(settings.data_dir)
    locks: dict[str, asyncio.Lock] = {}
    task_locks: dict[str, asyncio.Lock] = {}
    agents: dict[str, Agent] = {}
    task_agents: dict[str, Agent] = {}
    activity = DisplayActivity()
    shared_chats: dict[str, SharedChat] = {}
    shared_tasks: dict[str, SharedChat] = {}
    lessons: LessonStore | None = None

    def lesson_store() -> LessonStore:
        nonlocal lessons
        if not settings.learning_enabled:
            raise HTTPException(409, "Local learning is disabled in this installation")
        if lessons is None:
            lessons = LessonStore(settings.data_dir / "lessons.db", WindowsDataProtector())
        return lessons

    def available_tools(agent: Agent, request: ChatRequest) -> set[str]:
        return {
            schema["name"]
            for schema in agent.schemas()
            if (
                not schema["name"].startswith("browser_")
                or (settings.automation_enabled and request.allow_network)
            )
            and (
                not schema["name"].startswith("desktop_")
                or (settings.automation_enabled and request.allow_computer)
            )
        }

    def response(result: AgentResult) -> ChatResponse:
        return ChatResponse(
            content=result.content,
            steps=result.steps,
            tool_trace=list(result.tool_trace),
            task_id=result.task_id,
            status=result.status,
            pending_approval=result.pending_approval,
            changed_files=list(result.changed_files),
            verification_evidence=list(result.verification_evidence),
            conversation_id=result.conversation_id,
            language=result.language,
        )

    def changed_response(result: AgentResult) -> ChatResponse:
        activity.publish(result.status, result.task_id, result.steps)
        if result.task_id in shared_tasks:
            shared = shared_tasks[result.task_id]
            if result.conversation_id == shared.id and result.task_id == shared.task_id:
                shared.finish(response(result).model_dump())
        return response(result)

    def shared_chat(workspace: str) -> SharedChat:
        try:
            root = approved_workspace(workspace, settings.allowed_workspaces)
        except ToolError as exc:
            raise HTTPException(403, str(exc)) from exc
        return shared_chats.setdefault(str(root), SharedChat())

    def begin_shared(
        chat: SharedChat, content: str | None = None, continuing: bool = False
    ) -> None:
        try:
            chat.begin(content, continuing=continuing)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    def task_agent(task_id: str) -> Agent:
        agent = task_agents.get(task_id)
        if agent is None:
            raise HTTPException(status_code=404, detail="Task was not found in this process")
        return agent

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        yield
        await phone_pairing.close()

    app = FastAPI(
        title="EDITH Local API",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )

    def authenticate(
        request: Request,
        authorization: Annotated[str | None, Header()] = None,
        edith_session: Annotated[str | None, Cookie()] = None,
    ) -> None:
        scheme, _, credential = (authorization or "").partition(" ")
        if scheme.lower() == "bearer" and secrets.compare_digest(credential, token):
            return
        origin = request.headers.get("origin")
        allowed_origins = {f"http://127.0.0.1:{settings.port}", f"http://localhost:{settings.port}"}
        if phone_pairing.origin:
            allowed_origins.add(phone_pairing.origin)
        if origin and origin not in allowed_origins:
            raise HTTPException(403, "Cross-origin display requests are not permitted")
        if request.headers.get("sec-fetch-site") == "cross-site":
            raise HTTPException(403, "Cross-site display requests are not permitted")
        if not edith_session or not secrets.compare_digest(edith_session, token):
            raise HTTPException(status_code=401, detail="Display is not paired with EDITH")

    @app.get("/v1/display/pair-addresses", dependencies=[Depends(authenticate)])
    async def pair_addresses() -> dict[str, list[str]]:
        return {"addresses": lan_addresses()}

    @app.post("/v1/display/pair-qr", dependencies=[Depends(authenticate)])
    async def pair_qr(transport: str, host: str | None = None) -> dict[str, Any]:
        try:
            return await phone_pairing.qr(app, transport, host)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/v1/display/pair")
    async def pair_display(
        request: PairRequest, response: Response, raw: Request
    ) -> dict[str, bool]:
        if not consume_pairing(settings.data_dir, request.code):
            raise HTTPException(401, "Pairing link expired. Open EDITH from its launcher again.")
        response.set_cookie(
            "edith_session",
            token,
            httponly=True,
            samesite="strict",
            max_age=86400,
            path="/",
            secure=raw.url.scheme == "https",
        )
        return {"paired": True}

    live_model: LocalModelClient | None = None

    def shared_model() -> LocalModelClient:
        nonlocal live_model
        if agents:
            return next(iter(agents.values())).model
        if live_model is None:
            live_model = build_model(settings)
        return live_model

    install_hud(app, settings, authenticate, shared_model)
    install_pet(app)

    def share_agent_model(agent: Agent) -> None:
        nonlocal live_model
        if live_model is None:
            live_model = agent.model
        elif isinstance(agent.model, LocalModelClient):
            agent.model = live_model

    @app.get("/health")
    async def health() -> dict[str, Any]:
        model = build_model(settings)
        return {
            "status": "ok",
            "local_only": True,
            "model": settings.model,
            "model_available": await model.health(),
            "backend": settings.model_backend,
        }

    @app.get("/v1/runtime-status", dependencies=[Depends(authenticate)])
    async def runtime_status() -> dict[str, str]:
        model = shared_model()
        return {"phase": str(getattr(model, "runtime_phase", "idle"))}

    @app.get("/v1/workspaces", dependencies=[Depends(authenticate)])
    async def workspaces() -> dict[str, list[str]]:
        return {"workspaces": [str(path) for path in settings.allowed_workspaces]}

    @app.get("/v1/display/conversation", dependencies=[Depends(authenticate)])
    async def display_conversation(
        workspace: str,
        response: Response,
        after: int = Query(default=-1, ge=-1),
        wait: float = Query(default=20, ge=0, le=20),
    ) -> dict[str, Any]:
        response.headers["Cache-Control"] = "no-store"
        return await shared_chat(workspace).snapshot(after, wait)

    @app.post("/v1/display/conversation/new", dependencies=[Depends(authenticate)])
    async def new_display_conversation(workspace: str) -> dict[str, Any]:
        chat = shared_chat(workspace)
        old_id = chat.id
        try:
            chat.reset()
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        agent = agents.get(str(approved_workspace(workspace, settings.allowed_workspaces)))
        if agent:
            agent.conversations.pop(old_id, None)
            agent.conversation_languages.pop(old_id, None)
        return await chat.snapshot()

    @app.get("/v1/display/activity", dependencies=[Depends(authenticate)])
    async def display_activity(
        response: Response,
        after: int = Query(default=0, ge=0),
        wait: float = Query(default=20, ge=0, le=20),
    ) -> dict[str, Any]:
        response.headers["Cache-Control"] = "no-store"
        snapshot = await activity.read(after, wait)
        snapshot["stopped"] = EmergencyStop(settings.data_dir / "EMERGENCY_STOP").active
        return snapshot

    @app.get("/v1/capabilities", dependencies=[Depends(authenticate)])
    async def capabilities() -> dict[str, bool]:
        return {
            "learning": settings.learning_enabled,
            "automation": settings.automation_enabled,
            "shared_conversations": True,
        }

    @app.get("/v1/lessons", dependencies=[Depends(authenticate)])
    async def list_lessons(workspace: str) -> dict[str, Any]:
        try:
            root = approved_workspace(workspace, settings.allowed_workspaces)
        except ToolError as exc:
            raise HTTPException(403, str(exc)) from exc
        return {"lessons": lesson_store().list(root)}

    @app.delete("/v1/lessons/{lesson_id}", dependencies=[Depends(authenticate)])
    async def delete_lesson(lesson_id: str, workspace: str) -> dict[str, bool]:
        try:
            root = approved_workspace(workspace, settings.allowed_workspaces)
        except ToolError as exc:
            raise HTTPException(403, str(exc)) from exc
        return {"deleted": lesson_store().delete(root, lesson_id)}

    @app.post("/v1/emergency-stop", dependencies=[Depends(authenticate)])
    async def activate_emergency_stop() -> dict[str, bool]:
        EmergencyStop(settings.data_dir / "EMERGENCY_STOP").activate()
        activity.publish("emergency_stop")
        for task_id, agent in tuple(task_agents.items()):
            state = agent.tasks.get(task_id)
            if state.status not in {
                TaskStatus.COMPLETED,
                TaskStatus.FAILED,
                TaskStatus.CANCELLED,
                TaskStatus.BUDGET_EXHAUSTED,
            }:
                changed_response(agent.cancel(task_id))
        return {"active": True}

    @app.delete("/v1/emergency-stop", dependencies=[Depends(authenticate)])
    async def clear_emergency_stop() -> dict[str, bool]:
        EmergencyStop(settings.data_dir / "EMERGENCY_STOP").clear()
        activity.publish("ready")
        return {"active": False}

    @app.post("/v1/chat", response_model=ChatResponse, dependencies=[Depends(authenticate)])
    async def chat(request: ChatRequest) -> ChatResponse:
        try:
            workspace = approved_workspace(request.workspace, settings.allowed_workspaces)
        except ToolError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        # Route common Downloads questions directly to the Downloads workspace
        # so the model does not spend a turn guessing which root to inspect.
        if not request.shared_display and any(
            phrase in request.message.lower()
            for phrase in ("download folder", "downloads folder", "inside downloads")
        ):
            downloads = Path.home() / "Downloads"
            if downloads.is_dir():
                with suppress(ToolError):
                    workspace = approved_workspace(downloads, settings.allowed_workspaces)
        lock = locks.setdefault(str(workspace), asyncio.Lock())
        shared = shared_chat(request.workspace) if request.shared_display else None
        if shared and request.conversation_id and request.conversation_id != shared.id:
            raise HTTPException(409, "Conversation changed on another display; reconnect and retry")
        conversation_id = (
            shared.id if shared else request.conversation_id or secrets.token_urlsafe(16)
        )
        if shared:
            begin_shared(shared, request.message)
        try:
            async with lock:
                try:
                    agent = agents.get(str(workspace))
                    if agent is None:
                        agent = build_agent(settings, workspace)
                        share_agent_model(agent)
                        agents[str(workspace)] = agent
                    result = await agent.run(
                        request.message,
                        request.images,
                        contract=TaskContract(
                            goal=request.message,
                            approved_roots=[workspace],
                            allowed_tools=available_tools(agent, request),
                            max_iterations=settings.max_agent_steps,
                            network_allowed=settings.automation_enabled and request.allow_network,
                            computer_control_allowed=settings.automation_enabled
                            and request.allow_computer,
                        ),
                        retain_memory=request.retain_memory,
                        conversation_id=conversation_id,
                        learn=request.learn and settings.learning_enabled,
                    )
                except VisionError as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc
            task_agents[result.task_id] = agent
            task_locks[result.task_id] = asyncio.Lock()
            if shared:
                shared.task_id = result.task_id
                shared_tasks[result.task_id] = shared
            return changed_response(result)
        except BaseException:
            if shared:
                shared.failed()
            raise

    @app.post("/v1/tasks", response_model=ChatResponse, dependencies=[Depends(authenticate)])
    async def create_task(request: TaskRequest) -> ChatResponse:
        try:
            workspace = approved_workspace(request.workspace, settings.allowed_workspaces)
        except ToolError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        agent = agents.get(str(workspace))
        if agent is None:
            agent = build_agent(settings, workspace)
            share_agent_model(agent)
            agents[str(workspace)] = agent
        available = available_tools(agent, request)
        allowed = request.allowed_tools if request.allowed_tools is not None else available
        if not allowed.issubset(available):
            raise HTTPException(status_code=400, detail="Task requested unknown tools")
        contract = TaskContract(
            goal=request.message,
            approved_roots=[workspace],
            allowed_tools=allowed,
            network_allowed=settings.automation_enabled and request.allow_network,
            computer_control_allowed=settings.automation_enabled and request.allow_computer,
            destructive_actions_allowed=False,
            max_iterations=request.max_iterations,
            success_criteria=request.success_criteria,
            require_workspace_change=request.require_workspace_change,
            require_successful_command=request.require_successful_command,
            require_file_verification=request.require_file_verification,
            requires_confirmation=request.requires_confirmation,
        )
        shared = shared_chat(request.workspace) if request.shared_display else None
        if shared and request.conversation_id and request.conversation_id != shared.id:
            raise HTTPException(409, "Conversation changed on another display; reconnect and retry")
        conversation_id = (
            shared.id if shared else request.conversation_id or secrets.token_urlsafe(16)
        )
        if shared:
            begin_shared(shared, request.message)
        try:
            async with locks.setdefault(str(workspace), asyncio.Lock()):
                result = await agent.start(
                    request.message,
                    request.images,
                    contract,
                    retain_memory=request.retain_memory,
                    conversation_id=conversation_id,
                    learn=request.learn and settings.learning_enabled,
                )
            task_agents[result.task_id] = agent
            task_locks[result.task_id] = asyncio.Lock()
            if shared:
                shared.task_id = result.task_id
                shared_tasks[result.task_id] = shared
            return changed_response(result)
        except BaseException:
            if shared:
                shared.failed()
            raise

    @app.get(
        "/v1/tasks/{task_id}", response_model=ChatResponse, dependencies=[Depends(authenticate)]
    )
    async def task_status(task_id: str) -> ChatResponse:
        return response(task_agent(task_id).status(task_id))

    @app.post("/v1/tasks/{task_id}/approve", dependencies=[Depends(authenticate)])
    async def approve_task(task_id: str, request: ApprovalRequest) -> dict[str, str]:
        try:
            approval = task_agent(task_id).approve(task_id, request.call_id, request.ttl_seconds)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"approval_token": approval, "call_id": request.call_id}

    @app.post(
        "/v1/tasks/{task_id}/resume",
        response_model=ChatResponse,
        dependencies=[Depends(authenticate)],
    )
    async def resume_task(task_id: str, request: ResumeRequest) -> ChatResponse:
        task_agent(task_id)
        shared = shared_tasks.get(task_id)
        if shared:
            if (
                shared.task_id != task_id
                or shared.result is None
                or shared.result["status"] != "waiting_approval"
            ):
                raise HTTPException(409, "This task is no longer waiting for approval")
            begin_shared(shared, continuing=True)
        try:
            async with task_locks[task_id]:
                result = await task_agent(task_id).resume(task_id, request.approval_token)
        except ValueError as exc:
            if shared:
                shared.failed()
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except BaseException:
            if shared:
                shared.failed()
            raise
        return changed_response(result)

    @app.post(
        "/v1/tasks/{task_id}/input",
        response_model=ChatResponse,
        dependencies=[Depends(authenticate)],
    )
    async def provide_task_input(task_id: str, request: InputRequest) -> ChatResponse:
        task_agent(task_id)
        shared = shared_tasks.get(task_id)
        if shared:
            if (
                shared.task_id != task_id
                or shared.result is None
                or shared.result["status"] != "waiting_input"
            ):
                raise HTTPException(409, "This task is no longer waiting for input")
            begin_shared(shared, request.text, continuing=True)
        try:
            async with task_locks[task_id]:
                result = await task_agent(task_id).provide_input(task_id, request.text)
        except ValueError as exc:
            if shared:
                shared.failed()
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except BaseException:
            if shared:
                shared.failed()
            raise
        return changed_response(result)

    @app.post(
        "/v1/tasks/{task_id}/cancel",
        response_model=ChatResponse,
        dependencies=[Depends(authenticate)],
    )
    async def cancel_task(task_id: str) -> ChatResponse:
        return changed_response(task_agent(task_id).cancel(task_id))

    return app


def main() -> None:
    settings = Settings.from_env()
    print(f"EDITH local API: http://{settings.host}:{settings.port}")
    print(f"Approved workspaces: {', '.join(map(str, settings.allowed_workspaces))}")
    print(f"API token file: {settings.data_dir / 'api-token'}")
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
