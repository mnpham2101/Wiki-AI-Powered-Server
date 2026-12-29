# Wiki AI Powered Server

## Objective

A controlled, curated knowledge platform with an AI harness that answers user questions based on:

- **Uploaded documents** — indexed privately by user; isolated from other users
- **Curated knowledge base** — reviewed documents in `Knowledge/Core-KB/`; shared with all users

**Key design principle:** Prevent hallucination by returning "no information found" when neither the uploaded documents nor the knowledge base contain a relevant answer.

For detailed goals and comparisons with Jira, Confluence, NotebookLM, and Notion, see [Project Goals and Comparison](AI-Harness/docs/requirements/0.%20project_goals_and_comparison.md).

**Current status:** Milestone 1 — Document upload, curation workflow, isolated retrieval, and basic RAG answering. See [Milestone 1 plan](AI-Harness/docs/planning/AI_lvl2/milestone_1/README.md).

**Future objectives** (Milestone 2+):

- Daily tips & suggested reads from the knowledge base
- Consistent AI answer style (structure, tone, terminology)
- Server scalability for 1,000+ concurrent users

## Repository structure

```
Wiki-AI-Powered-Server/
├── AI-Harness/    # Core AI harness — ingestion, vector search, LLM query, review agents
└── Knowledge/      # Pre-trained knowledge base documents (shared across all workspaces)
```

For internal implementation details of the AI harness, see [AI-Harness/README.md](AI-Harness/README.md).

## Usage

### Prerequisites

- **Python 3.12** and **Node.js 18+** (see [AI-Harness/README.md#prerequisites](AI-Harness/README.md#prerequisites) for download links and package manager options)
- Internet connection (LLM calls to OpenAI APIs)
- Valid OpenAI API key from [platform.openai.com](https://platform.openai.com)
- `AI-Harness/.env` configured with your key (copy from `AI-Harness/.env.example`)

For full setup instructions and troubleshooting, see [AI-Harness/README.md](AI-Harness/README.md).

### Quick Start

**Step 1:** One-time setup (virtual environment, packages, npm)
- See [AI-Harness/README.md#setup--one-time-per-machine](AI-Harness/README.md#setup--one-time-per-machine)

**Step 2:** Make sure each new terminal shows `(.venv)` in the prompt. VS Code terminals do this for you. In any other terminal, activate it from the `AI-Harness` folder:

```bash
.\.venv\Scripts\Activate.ps1      # Windows PowerShell
source .venv/bin/activate         # macOS / Linux
```

Details, other shells and errors: [AI-Harness/README.md#activate-the-virtual-environment](AI-Harness/README.md#activate-the-virtual-environment).

**Then start three services** in separate terminals, each from the `AI-Harness` folder

**Terminal 1 — Backend (port 8001)**
```bash
cd backend
python run_backend.py
```

**Terminal 2 — AI Service (port 8002)**
```bash
cd AI
python run_ai.py
```

**Terminal 3 — Frontend (port 5174)**
```bash
cd frontend/lvl2
npm run dev
```

**Step 3:** Open browser and sign in
- Go to **http://localhost:5174** (or the `VITE_DEV_PORT` set in `.env`)
- Sign in with one of the mock accounts below

## User Roles & Privileges

Five role-based access levels, each with different permissions:

| Role | Permissions |
|------|-------------|
| **system_admin** | User management, system monitoring, AI guardrails |
| **workspace_admin** | Team member management, workspace statistics |
| **knowledge_curator** | Review and approve documents into core knowledge base |
| **editor** | Upload personal documents, query AI, see token usage |
| **viewer** | Query AI and browse knowledge base (read-only) |

## Mock Accounts for Testing

Use these credentials for local development and testing. **No password verification yet** — just enter the user ID to sign in:

| User ID | Role | Purpose |
|---------|------|---------|
| `admin` | system_admin | Full platform access, user management |
| `curator` | knowledge_curator | Document review and approval |
| `editor` | editor | Document uploads and queries |
| `viewer` | viewer | Read-only query access |

The backend creates these accounts automatically on first run. You can add more users via the admin panel.

## Credits

This project was done as part of a study group. The following people made contributions of various levels:
- Bùi Trọng Khoa
- Lương Văn Giang
- To Thanh Nghia
- Truong Phu Quoc

