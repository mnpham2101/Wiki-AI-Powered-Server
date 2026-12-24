# Wiki AI Powered Server

## Objective

One controlled, curated knowledge platform with an AI harness that can be shipped on its own. It aims to answer user questions based on:

- **Uploaded documents** — processed and indexed by the AI harness, private to the user who uploaded them.
- **Curated knowledge base** — reviewed documents stored in the `Knowledge/` folder, available to all users' queries by default.

To prevent hallucination, the AI should return "no information found" when neither the uploaded documents nor the knowledge base contain a relevant answer.

For the detailed goals, their status and a comparison with Jira, Confluence, NotebookLM and Notion, see [Project Goals and Comparison](AI-Harness/docs/requirements/0.%20project_goals_and_comparison.md). The current milestone is described in the [Milestone 2 plan](AI-Harness/docs/planning/AI_lvl2/milestone_2/README.md).

Additional objectives:

- **Daily tips & suggested reads** — AI generates tips of the day and short articles reworded from the knowledge base and human-approved documents, presented as suggested reading on the front page.
- **Consistent answer style** — AI responds with a defined structure and tone, trained to deliver concise, accurate, and well-explained engineering knowledge.
- **Server-hosted, scalable** — runs on a server with the capacity to support up to 1,000 concurrent users.

## Repository structure

```
Wiki-AI-Powered-Server/
├── AI-Harness/    # Core AI harness — ingestion, vector search, LLM query, review agents
└── Knowledge/      # Pre-trained knowledge base documents (shared across all workspaces)
```

For internal implementation details of the AI harness, see [AI-Harness/README.md](AI-Harness/README.md).

## Usage

**Prerequisites:**

- Internet connection (LLM calls go to Google Gemini / OpenAI cloud APIs)
- Valid API key from [Google AI Studio](https://aistudio.google.com) or [OpenAI](https://platform.openai.com)
- `AI-Harness/.env` configured with your key (copy from `AI-Harness/.env.example`)

For full setup instructions, environment file format, and API reference, see [AI-Harness/README.md](AI-Harness/README.md).

The first run on a machine needs one-time setup (virtual environment, packages, `npm install`), described in [AI-Harness/README.md](AI-Harness/README.md#setup--one-time-per-machine).

**Start the three services**, each in its own terminal from the `AI-Harness` folder:

```powershell
# Terminal 1: backend (port 8001)
cd AI-Harness\backend
..\.venv\Scripts\python.exe run_backend.py

# Terminal 2: AI service (port 8002)
cd AI-Harness\AI
..\.venv\Scripts\python.exe run_ai.py

# Terminal 3: frontend (port 5174)
cd AI-Harness\frontend\lvl2
npm run dev
```

Then open **http://localhost:`<VITE_DEV_PORT>`/** in your browser. The port is set by `VITE_DEV_PORT` in `AI-Harness/.env` (default `5174`). On Mac/Linux, replace `..\.venv\Scripts\python.exe` with `../.venv/bin/python`.

## User Roles & Privileges

The AI Harness supports role-based access with five user types — each with different permissions for querying, uploading, reviewing, and administration.

**Who can do what:**

- **system_admin**: Full platform control — user management, AI guardrails, token budgets, system monitoring
- **workspace_admin**: Manage team members, view workspace statistics
- **knowledge_curator**: Review/approve user documents into core knowledge base, and manages daily tips or article written from core knowledge base
- **editor**: Upload personal documents for AI knowledge, full query and chat access, see token usage
- **viewer**: Query AI and browse knowledge base only (read-only, no uploads)

## Mock Accounts for Testing

Use these credentials for local development and testing:

| Email | Password | Role | Purpose |
|-------|----------|------|---------|
| admin@wiki.local | admin123 | system_admin | Full platform access, user management |
| wsadmin@wiki.local | admin123 | workspace_admin | Workspace management, team oversight |
| editor@wiki.local | editor123 | editor | Document uploads and queries |
| viewer@wiki.local | viewer123 | viewer | Read-only access to queries |

## Credits

This project was done as part of a study group. The following people made contributions of various levels:
- Bùi Trọng Khoa
- Lương Văn Giang
- To Thanh Nghia
- Truong Phu Quoc

