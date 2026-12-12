"""The student MCP server at /mcp: the official Python MCP SDK's low-level
``Server`` over streamable HTTP (stateless, JSON responses), and the one tool
registry every tool goes through.

The HTTP gate in front of it (routes/mcp_server.py -> gate.admit) has already
verified the bearer token, the flag and the per-connection rate limit, and
stamped the request state with the principal, the db subject and the
``enforce`` db mode. The SDK runs handlers in its session manager's task, not
the request's, so :func:`_call` binds that state back
(``request_context.bound_to_request_state``) before a tool body runs: a tool
reads and writes as the student, never as the service role.

Every call emits ``mcp.tool_called`` (tool, ok, latency, an error code; never
arguments or results). A tool body is a plain function over an existing
service (spec: "each tool is a thin wrapper over an existing service
function, not an HTTP call back into the API").
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass

import mcp_types as types
from pydantic import BaseModel, ConfigDict, ValidationError

from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from services import request_context
from services.mcp import events
from services.mcp.tokens import Principal
from services.mcp.whoami import whoami

logger = logging.getLogger(__name__)

#: Where the gate leaves the principal on the request's shared state.
PRINCIPAL_KEY = "mcp_principal"

INSTRUCTIONS = (
    "Sapling is the student's study app. These tools read and save the "
    "student's own study material. Everything you save is marked as made by "
    "Claude and the student reviews it in Sapling."
)


class NoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True)
class ToolSpec:
    name: str
    title: str
    description: str
    args: type[BaseModel]
    run: Callable[[Principal, BaseModel], dict]
    read_only: bool = True


TOOLS: dict[str, ToolSpec] = {}


def register(spec: ToolSpec) -> ToolSpec:
    if spec.name in TOOLS:
        raise ValueError(f"MCP tool {spec.name!r} registered twice")
    TOOLS[spec.name] = spec
    return spec


register(ToolSpec(
    name="whoami",
    title="Who am I in Sapling",
    description="The Sapling student this connection acts for: their name and "
                "the codes of the courses they are enrolled in.",
    args=NoArgs,
    run=lambda principal, _args: whoami(principal),
))


def _tool_listing(spec: ToolSpec) -> types.Tool:
    schema = spec.args.model_json_schema()
    schema.setdefault("properties", {})
    return types.Tool(
        name=spec.name, title=spec.title, description=spec.description, input_schema=schema,
        annotations=types.ToolAnnotations(
            title=spec.title, read_only_hint=spec.read_only, destructive_hint=False,
            open_world_hint=False,
        ),
    )


async def _list_tools(_ctx, _params) -> types.ListToolsResult:
    return types.ListToolsResult(tools=[_tool_listing(s) for s in TOOLS.values()])


def _error(text: str) -> types.CallToolResult:
    return types.CallToolResult(content=[types.TextContent(type="text", text=text)], is_error=True)


def _state_of(ctx) -> dict | None:
    request = getattr(ctx, "request", None)
    scope = getattr(request, "scope", None)
    state = scope.get("state") if isinstance(scope, dict) else None
    return state if isinstance(state, dict) else None


async def _run(spec: ToolSpec, principal: Principal, args: BaseModel, state: dict) -> dict:
    with request_context.bound_to_request_state(
        state, method="POST", request_id=state.get("request_id"),
    ):
        return await asyncio.to_thread(spec.run, principal, args)


async def _call_tool(ctx, params: types.CallToolRequestParams) -> types.CallToolResult:
    spec = TOOLS.get(params.name)
    if spec is None:
        return _error(f"Unknown tool: {params.name}")
    state = _state_of(ctx)
    principal = state.get(PRINCIPAL_KEY) if state else None
    if not isinstance(principal, Principal) or state is None:
        # Never reached through the gate; refuse rather than run unattributed.
        return _error("Not signed in.")
    started = time.perf_counter()
    error_code = None
    try:
        args = spec.args.model_validate(params.arguments or {})
        result = await _run(spec, principal, args, state)
    except ValidationError as exc:
        error_code = "invalid_arguments"
        fields = sorted({".".join(str(p) for p in e["loc"]) for e in exc.errors()})
        return _error(f"Invalid arguments: {', '.join(fields) or 'unexpected input'}.")
    except Exception:
        error_code = "internal"
        logger.exception("mcp tool %s failed", spec.name)
        return _error("Sapling could not finish that. Try again in a moment.")
    finally:
        events.tool_called(
            principal.user_id, principal.connection_id, spec.name, ok=error_code is None,
            latency_ms=round((time.perf_counter() - started) * 1000), error_code=error_code,
        )
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False))],
        structured_content=result,
    )


SERVER = Server(
    "sapling",
    version="1.0.0",
    title="Sapling",
    instructions=INSTRUCTIONS,
    on_list_tools=_list_tools,
    on_call_tool=_call_tool,
)


@asynccontextmanager
async def _session_manager():
    """A fresh stateless manager per request: nothing is kept between
    requests (no MCP session ids, no server-side streams), so any replica
    answers any request and no lifespan wiring is needed."""
    manager = StreamableHTTPSessionManager(app=SERVER, json_response=True, stateless=True)
    async with manager.run():
        yield manager


async def handle(scope, receive, send) -> None:
    """Serve one authenticated /mcp request through the SDK."""
    async with _session_manager() as manager:
        await manager.handle_request(scope, receive, send)
