"""MCP server exposing your Open eClass courses to Claude."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer

from eclass_client import EclassClient
from extract import extract_text

HERE = Path(__file__).parent
load_dotenv(HERE / ".env")
logging.getLogger("httpx").setLevel(logging.WARNING)

client = EclassClient(
    os.environ.get("ECLASS_URL", "https://eclass.uniwa.gr"),
    os.environ["ECLASS_USERNAME"],
    os.environ["ECLASS_PASSWORD"],
)
DOWNLOAD_DIR = Path(os.environ.get("ECLASS_DOWNLOAD_DIR", HERE / "downloads"))

mcp = MCPServer(
    "eclass",
    instructions=(
        "Access the user's Open eClass (university LMS) courses. Call list_courses first "
        "to get course codes (e.g. MSCICT103), then use them with the other tools."
    ),
)


@mcp.tool()
def list_courses() -> list[dict]:
    """List the courses the user is enrolled in (code, title, teacher)."""
    return client.list_courses()


@mcp.tool()
def get_course_tools(course: str) -> list[dict]:
    """List the tools/modules enabled in a course (documents, announcements, work, agenda...)."""
    return client.course_tools(course)


@mcp.tool()
def get_announcements(course: str, limit: int = 20) -> list[dict]:
    """Get the latest announcements of a course, newest first, with full text."""
    return client.announcements(course, limit)


@mcp.tool()
def get_all_announcements(limit_per_course: int = 5) -> list[dict]:
    """Get the latest announcements across all enrolled courses."""
    out = []
    for c in client.list_courses():
        for a in client.announcements(c["code"], limit_per_course):
            out.append({"course": c["code"], "course_title": c["title"], **a})
    return out


@mcp.tool()
def list_documents(course: str, folder: str = "/") -> list[dict]:
    """List files and folders in a course's Documents. Pass a folder's `folder` value to open it."""
    return client.documents(course, folder)


@mcp.tool()
def download_document(url: str) -> str:
    """Download an eClass file (a document `url`) to the local downloads folder and return its path."""
    return str(client.download(url, DOWNLOAD_DIR))


@mcp.tool()
def read_document(url: str, start_page: int = 1, end_page: int | None = None) -> dict:
    """Download an eClass file and return its text so you can read it.

    Works for PDF (by page), PowerPoint .pptx (by slide), Word .docx, Excel .xlsx,
    plain-text/code files and .zip listings. Use start_page/end_page for long files.
    Also works for assignment attachment URLs from get_assignment_details.
    """
    path = client.download(url, DOWNLOAD_DIR)
    return extract_text(path, start_page, end_page)


@mcp.tool()
def get_assignments(course: str) -> list[dict]:
    """List a course's assignments with deadline, submission status and grade."""
    return client.assignments(course)


@mcp.tool()
def get_all_assignments() -> list[dict]:
    """List assignments across all enrolled courses."""
    out = []
    for c in client.list_courses():
        for a in client.assignments(c["code"]):
            out.append({"course": c["code"], "course_title": c["title"], **a})
    return out


@mcp.tool()
def get_assignment_details(course: str, assignment_id: str) -> dict:
    """Get the full description, dates and attached files of one assignment."""
    return client.assignment_details(course, assignment_id)


if __name__ == "__main__":
    mcp.run()
