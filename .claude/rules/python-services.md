---
paths:
  - "AI-Harness/AI/**"
  - "AI-Harness/backend/**"
  - "AI-Harness/integration_tests/**"
---

# Python services

- The backend never imports AI packages.
- Tests run offline with fakes. Tests that call a real model are marked `live`.
- Keys live only in `AI-Harness/.env`.
