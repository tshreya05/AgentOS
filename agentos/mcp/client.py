"""MCP client wrapper: start the read-only filesystem server, discover its tools,
validate inputs and outputs, enforce timeouts, and record every call for the audit trail.

    async with FilesystemTools(approved_dir) as fs:
        files = await fs.list_files()
        lines = await fs.read_resume("resume.pdf")
        fs.audit   # list of ToolCall records
"""

from __future__ import annotations

import sys
import time
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Self

import anyio
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

REQUIRED_TOOLS = {"list_files", "read_resume"}


class ToolFailure(RuntimeError):
    """A tool call that failed: refused, timed out, or returned something invalid."""


class ResumeLineOut(BaseModel):
    n: int = Field(ge=1)
    text: str
    section: str | None = None
    heading: bool = False


_LINES = TypeAdapter(list[ResumeLineOut])
_FILES = TypeAdapter(list[str])


@dataclass
class ToolCall:
    tool: str
    arguments: dict[str, Any]
    ok: bool
    duration_ms: int
    error: str = ""
    result_summary: str = ""


@dataclass
class FilesystemTools:
    approved_dir: Path
    timeout_s: float = 30.0
    audit: list[ToolCall] = field(default_factory=list)
    _session: ClientSession | None = None
    _stack: AsyncExitStack | None = None

    async def __aenter__(self) -> Self:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "agentos.mcp.fs_server", str(Path(self.approved_dir).resolve())],
        )
        self._stack = AsyncExitStack()
        read, write = await self._stack.enter_async_context(stdio_client(params))
        self._session = await self._stack.enter_async_context(ClientSession(read, write))
        with anyio.fail_after(self.timeout_s):
            await self._session.initialize()
            tools = await self._session.list_tools()
        found = {t.name for t in tools.tools}
        missing = REQUIRED_TOOLS - found
        if missing:
            raise ToolFailure(f"server is missing tools: {sorted(missing)}")
        not_read_only = [t.name for t in tools.tools
                         if not (t.annotations and t.annotations.read_only_hint)]
        if not_read_only:
            raise ToolFailure(f"refusing a server with non-read-only tools: {not_read_only}")
        self.available_tools = sorted(found)
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self._stack is not None:
            await self._stack.aclose()

    async def _call(self, tool: str, arguments: dict[str, Any]) -> Any:
        if tool not in REQUIRED_TOOLS:
            raise ToolFailure(f"tool not allowed: {tool}")
        assert self._session is not None, "use inside 'async with'"
        start = time.perf_counter()
        record = ToolCall(tool, dict(arguments), ok=False, duration_ms=0)
        self.audit.append(record)
        try:
            with anyio.fail_after(self.timeout_s):
                result = await self._session.call_tool(tool, arguments)
            if getattr(result, "is_error", False):
                text = " ".join(getattr(c, "text", "") for c in result.content)
                raise ToolFailure(text or f"{tool} failed")
            structured = getattr(result, "structured_content", None) or {}
            if "result" not in structured:
                raise ToolFailure(f"{tool} returned no structured result")
            record.ok = True
            return structured["result"]
        except TimeoutError as exc:
            record.error = f"timed out after {self.timeout_s}s"
            raise ToolFailure(record.error) from exc
        except ToolFailure as exc:
            record.error = str(exc)
            raise
        finally:
            record.duration_ms = round((time.perf_counter() - start) * 1000)

    async def list_files(self) -> list[str]:
        files = _FILES.validate_python(await self._call("list_files", {}))
        self.audit[-1].result_summary = f"{len(files)} files"
        return files

    async def read_resume(self, path: str) -> list[ResumeLineOut]:
        if not isinstance(path, str) or not path or len(path) > 260:
            raise ToolFailure("invalid path argument")
        raw = await self._call("read_resume", {"path": path})
        try:
            lines = _LINES.validate_python(raw)
        except ValidationError as exc:
            self.audit[-1].ok = False
            self.audit[-1].error = "invalid tool output"
            raise ToolFailure("read_resume returned malformed lines") from exc
        self.audit[-1].result_summary = f"{len(lines)} lines"
        return lines
