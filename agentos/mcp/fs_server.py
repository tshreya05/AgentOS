"""Read-only Filesystem MCP server, scoped to one approved folder.

    python -m agentos.mcp.fs_server <approved_dir>     (or set AGENTOS_APPROVED_DIR)

Least privilege: two tools, both read-only. No write, delete, move or search outside the folder.
Every path is resolved and must stay inside the approved folder (no "..", no absolute paths,
no symlinks that point out). Only resume-type files are readable.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from agentos.parsing.resume import load_resume

ALLOWED_SUFFIXES = {".pdf", ".docx", ".txt", ".md"}
MAX_BYTES = 5 * 1024 * 1024
MAX_FILES = 200
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)


class AccessDenied(ToolError):
    """A refused path. Reported to the client as a normal tool error, not a crash."""


def resolve_inside(root: Path, relative: str) -> Path:
    """The real path of `relative` under `root`, or AccessDenied."""
    if not relative or "\x00" in relative:
        raise AccessDenied("empty or invalid path")
    candidate = Path(relative)
    if candidate.is_absolute() or candidate.drive:
        raise AccessDenied("absolute paths are not allowed")
    resolved = (root / candidate).resolve()
    if not resolved.is_relative_to(root):
        raise AccessDenied("path is outside the approved folder")
    if resolved.suffix.lower() not in ALLOWED_SUFFIXES:
        raise AccessDenied(f"file type {resolved.suffix or '(none)'} is not allowed")
    if not resolved.is_file():
        raise AccessDenied("file not found")
    if resolved.stat().st_size > MAX_BYTES:
        raise AccessDenied("file is too large")
    return resolved


def build_server(root: Path) -> MCPServer:
    root = root.resolve()
    if not root.is_dir():
        raise SystemExit(f"approved folder does not exist: {root}")
    server = MCPServer(
        name="agentos-fs",
        instructions="Read-only access to the user's approved resume folder.",
    )

    @server.tool(annotations=READ_ONLY)
    def list_files() -> list[str]:
        """List readable files (pdf, docx, txt, md) in the approved folder, as relative paths."""
        found = sorted(
            p.relative_to(root).as_posix()
            for p in root.rglob("*")
            if p.is_file() and p.suffix.lower() in ALLOWED_SUFFIXES
            and p.resolve().is_relative_to(root)
        )
        return found[:MAX_FILES]

    @server.tool(annotations=READ_ONLY)
    def read_resume(path: str) -> list[dict]:
        """Read a resume and return its numbered lines: [{n, text, section, heading}].

        `path` is relative to the approved folder, as returned by list_files.
        """
        resume = load_resume(resolve_inside(root, path))
        return [
            {"n": ln.number, "text": ln.text, "section": ln.section, "heading": ln.is_heading}
            for ln in resume.lines
        ]

    return server


def main() -> None:
    folder = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("AGENTOS_APPROVED_DIR")
    if not folder:
        raise SystemExit("usage: python -m agentos.mcp.fs_server <approved_dir>")
    build_server(Path(folder)).run("stdio")


if __name__ == "__main__":
    main()
