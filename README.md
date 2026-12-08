# Wiki AI Powered Server

## Objective

A local AI harness that answers user questions based on:

- **Uploaded documents** — processed and indexed by the AI harness at query time.
- **Pre-trained knowledge base** — a curated set of documents stored in the `Knowledge/` folder, available to all queries by default.

To prevent hallucination, the AI returns "no information found" when neither the uploaded documents nor the knowledge base contain a relevant answer.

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

See [AI-Harness/README.md](AI-Harness/README.md) for setup, running the backend and frontend, and API reference.

## Credits

This project was done as part of a study group. The following people made contributions of various levels:
- Bùi Trọng Khoa
- Lương Văn Giang
- To Thanh Nghia
- Truong Phu Quoc

