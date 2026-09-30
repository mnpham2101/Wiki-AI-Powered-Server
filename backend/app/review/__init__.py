"""Human-in-the-loop review gate between parsing and embedding (TASK: document review).

`/api/upload` parses and chunks a document (TASK-202) but no longer embeds it.
The chunks are held here as a `DocumentReview` (`pending_review`); a human
edits/approves/rejects it, and only `approve` triggers `index_chunks`
(TASK-301) - so nothing reaches the vector store without sign-off.
"""
from .models import DocumentReview, ReviewStatus

__all__ = ["DocumentReview", "ReviewStatus"]

# `router` is deliberately not re-exported here: app.review.routes imports
# app.api.routes_files (for check_ids), which imports app.review.models -
# eagerly importing .routes from this __init__ would make that a cycle.
# Import it directly: `from app.review.routes import router`.
