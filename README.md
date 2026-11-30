# Wiki AI Powered Server

## Objective

A local AI harness that answers user questions based on:

- **Uploaded documents** — processed and indexed by the AI harness at query time.
- **Pre-trained knowledge base** — a curated set of documents stored in the `Knowledge/` folder, available to all queries by default.

To prevent hallucination, the AI returns "no information found" when neither the uploaded documents nor the knowledge base contain a relevant answer.

## Repository structure

```
Wiki-AI-Powered-Server/
├── AI-Hardness/    # Core AI harness — ingestion, vector search, LLM query, review agents
└── Knowledge/      # Pre-trained knowledge base documents (shared across all workspaces)
```

For internal implementation details of the AI harness, see [AI-Hardness/README.md](AI-Hardness/README.md).

## Usage

See [AI-Hardness/README.md](AI-Hardness/README.md) for setup, running the backend and frontend, and API reference.
