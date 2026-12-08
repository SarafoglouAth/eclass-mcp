# eclass-mcp

An [MCP](https://modelcontextprotocol.io) server that lets Claude read your [Open eClass](https://www.openeclass.org/) courses: announcements, documents (PDF, PowerPoint, Word, Excel), assignments, deadlines and grades.

Tested on `eclass.uniwa.gr` (Open eClass 4.4.2). Other universities running Open eClass 4.x should work by changing `ECLASS_URL`.

> Unofficial project, not affiliated with GUnet or any university. It is **read-only**: it never submits, posts or changes anything.

## How it works

Many eClass sites switch off the official REST API (`/api/`). This server instead logs in the way the eClass mobile app does (`/modules/mobile/mlogin.php`). It then uses that session to read the normal course pages. Because it reads HTML, a future eClass update that changes page layouts may break some tools.

## Requirements

- [Claude Code](https://docs.claude.com/en/docs/claude-code/overview)
- [uv](https://docs.astral.sh/uv/getting-started/installation/) (it installs Python 3.11+ and the dependencies for you)
- An Open eClass account (username and password, not SSO-only)

## Setup

1. Clone the repo:

   ```
   git clone https://github.com/SarafoglouAth/eclass-mcp.git
   cd eclass-mcp
   ```

2. Copy `.env.example` to `.env` and fill in your details:

   ```
   ECLASS_URL=https://eclass.uniwa.gr
   ECLASS_USERNAME=your_username
   ECLASS_PASSWORD='your_password'
   # optional: where downloaded files go (default: ./downloads)
   # ECLASS_DOWNLOAD_DIR=/path/to/folder
   ```

   `.env` is gitignored. It holds your password in plain text, so keep it private.

3. Register the server with Claude Code. Use the full path to the cloned folder:

   ```
   claude mcp add --scope user eclass -- uv run --directory /full/path/to/eclass-mcp python server.py
   ```

   On Windows, use forward slashes, e.g. `C:/Users/you/eclass-mcp`. `--scope user` makes it available in every project. Leave it out to add it to the current project only.

4. Start Claude Code and check the connection with `/mcp`. `eclass` should show as connected.

## Usage

Just ask in plain language, for example:

- "What's new on eClass?"
- "Do I have any assignments due this week?"
- "Summarise the latest lecture slides for MSCICT103"
- "Read the description of assignment 2 in Networks and its attachments"

## Tools

| Tool | What it does |
|---|---|
| `list_courses` | Enrolled courses (code, title, teacher) |
| `get_course_tools(course)` | Modules enabled in a course |
| `get_announcements(course, limit)` | Announcements with full text |
| `get_all_announcements(limit_per_course)` | Latest announcements across all courses |
| `list_documents(course, folder)` | Files and folders in Documents |
| `download_document(url)` | Saves a file to the downloads folder and returns its path |
| `read_document(url, start_page, end_page)` | Downloads a file and returns its text (PDF by page, .pptx by slide, .docx, .xlsx, text/code, .zip listing) |
| `get_assignments(course)` | Assignments with deadline, submission status and grade |
| `get_all_assignments()` | Assignments across all courses |
| `get_assignment_details(course, assignment_id)` | Full assignment text and attachments |

## Troubleshooting

- **`eClass login failed`**: check `ECLASS_USERNAME` / `ECLASS_PASSWORD` in `.env`. Quote the password if it contains `#`, spaces or `$`.
- **Server shows as failed in `/mcp`**: run `uv run python server.py` in the folder to see the error.
- **Empty results for a course**: that module may be disabled in the course. `get_course_tools` shows which ones are on.

## License

MIT
