# Manual Test Setup and Clean-up

Shared by all the manual test guides in this folder. The tests are integration tests: you work in the web app and check the console logs.

## Before a manual test

1. Set up the environment as described in the [AI-Harness README](../../../../README.md): [install](../../../../README.md#setup--one-time-per-machine), [`.env`](../../../../README.md#environment-setup), [terminals and virtual environment](../../../../README.md#activate-the-virtual-environment), [LLM key check](../../../../README.md#check-the-llm-keys).
2. Open `AI-Harness/.env` in your editor. Set these three lines so the test uses its own data folder, and note the old values:

   ```env
   KNOWLEDGE_ROOT=manual-test-data/Knowledge
   SQLITE_PATH=manual-test-data/harness.db
   CHROMA_PATH=manual-test-data/chroma
   ```

3. Delete the `AI-Harness/manual-test-data` folder if an earlier test left one, so you start empty.
4. [Start the services](../../../../README.md#start-the-services--three-terminals) in new terminals, so no variable set earlier in a shell overrides `.env`. Open `http://localhost:5174`.

The guides call the backend terminal the **backend log** and the AI service terminal the **AI log**. The admin user is the `SEED_ADMIN_ID` in `.env` (`admin` by default).

## After a manual test

1. Sign out in the browser and stop the services with `Ctrl+C`.
2. Delete the `AI-Harness/manual-test-data` folder in your file manager or the VS Code Explorer.
3. Put your old values back in `AI-Harness/.env`.
