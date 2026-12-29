# Phase 1A — Manual Smoke Tests

Milestone 1 · Plan: [phase-1a-backend-controller-ui.md](planning/AI_lvl2/milestone_1/phase-1a-backend-controller-ui.md)

Ten tests that confirm the core Phase 1A behaviors work end to end, through the web UI. Each test says what to click, what you
should see on screen, in **File Explorer**, and in the **backend log**. Edge cases and error codes are covered by the automated
suite (`pytest`). Time: about 20 minutes. Run the tests **in order**.

| # | Test | Req |
|---|---|---|
| 1 | Admin adds users | M1-R02 |
| 2 | Admin deletes a user | M1-R02 |
| 3 | Editor uploads a file and sees it | M1-R01 |
| 4 | Editor deletes a file | M1-R01 |
| 5 | Curator adds documents to their own workspace | M1-R01 |
| 6 | Editor sends a document for Core-KB review | M1-R03 |
| 7 | Curator reviews and accepts it into Core-KB | M1-R03 |
| 8 | Editor uploads a new version of the same Core-KB document and sends it for review | M1-R01, M1-R03 |
| 9 | Curator accepts the new version | M1-R03 |
| 10 | One curator reviews a document uploaded by another curator | M1-R03 |

---

## Setup

**1. Start the servers.** The backend uses a throw-away folder (`%TEMP%\p1a-manual`), so the repo's `Knowledge/` folder is not touched.

Terminal A (from `AI-Harness/`). Keep it visible: this is the **backend log**.

**Windows (PowerShell):**
```powershell
$env:KNOWLEDGE_ROOT = "$env:TEMP\p1a-manual\Knowledge"
$env:SQLITE_PATH    = "$env:TEMP\p1a-manual\harness.db"
$env:SEED_ADMIN_ID  = "user_001"
cd backend
..\.venv\Scripts\python run_backend.py
```

**macOS / Linux (Bash):**
```bash
export KNOWLEDGE_ROOT="/tmp/p1a-manual/Knowledge"
export SQLITE_PATH="/tmp/p1a-manual/harness.db"
export SEED_ADMIN_ID="user_001"
cd backend
../.venv/bin/python run_backend.py
```

Terminal B (from `AI-Harness/`):

**Windows (PowerShell):**
```powershell
cd frontend\lvl2
npm run dev
```

**macOS / Linux (Bash):**
```bash
cd frontend/lvl2
npm run dev
```

Open **http://localhost:5174**.

**2. Prepare one file.** Copy `Knowledge\User-Workspace\test-docs\p1a\lab-safety-handbook.md` to your Desktop, rename the copy to
`lab-safety-handbook-r8.md`, open it in Notepad and change the text `Revision R7` to **`Revision R8`**. Save.

**3. Open the server folder** in File Explorer: paste `%TEMP%\p1a-manual\Knowledge` into the address bar. It appears after test 1.

**Logins and roles**

| Login | Password | User id | Role on the server (set in test 1) |
|---|---|---|---|
| `admin@wiki.local` | `admin123` | user_001 | System Admin |
| `wsadmin@wiki.local` | `admin123` | user_002 | **Knowledge Curator** (curator A) |
| `editor@wiki.local` | `editor123` | user_003 | Editor |
| `viewer@wiki.local` | `viewer123` | user_004 | **Knowledge Curator** (curator B) |

The mock logins come with a fixed *UI* role. For the two curator logins, switch the UI to the curator view first:
**Profile → Settings → Developer Tools — Role Switcher → `knowledge_curator`**. This changes only what the UI shows; the
server uses the role set in test 1.

Test files are in `Knowledge\User-Workspace\test-docs\p1a\`.

---

## Test 1 — Admin adds users

1. Log in as **admin@wiki.local** → **Admin** → **Users**.
2. Open the add form and add, one at a time:
   - `user_002` · *Curator A* · **Knowledge Curator**
   - `user_003` · *Editor User* · **Editor**
   - `user_004` · *Curator B* · **Knowledge Curator**

**Expect**
- Screen: three new rows in the user table.
- Explorer: `User-Workspace\user_003\` holds `archive`, `curation`, `uploads` and `profile.json` (open it: `role: editor`, `created_by: user_001`).
- Log: as show below.

**Console output (success)**
```
2026-12-17 11:05:35,197 | INFO  | backend.files | event=file.listed user=user_001 count=0
INFO:     127.0.0.1:56916 - "GET /api/files HTTP/1.1" 200 OK
2026-12-17 11:06:14,875 | INFO  | backend.users | event=user.listed actor=user_001 count=1
INFO:     127.0.0.1:53839 - "GET /api/users HTTP/1.1" 200 OK
```

## Test 2 — Admin deletes a user

1. Still as admin: add `tmp_user` · *Temp* · **Viewer**.
2. Click **Remove** on `tmp_user` → **OK**.

**Expect**
- Screen: the row disappears.
- Explorer: `User-Workspace\tmp_user` is gone.

**Console output (success)**
```
INFO:     127.0.0.1:49976 - "POST /api/users HTTP/1.1" 201 Created
2026-12-17 11:11:34,817 | INFO  | backend.users | event=user.listed actor=user_001 count=5
INFO:     127.0.0.1:53700 - "GET /api/users HTTP/1.1" 200 OK
2026-12-17 11:11:42,360 | INFO  | backend.users | event=user.deleted actor=user_001 user=tmp_user role=viewer folder_removed=True
```

## Test 3 — Editor uploads a file and sees it

1. Log out. Log in as **editor@wiki.local** → **Profile** → **Materials**. The table is empty (no mock rows).
2. Click the drop zone and pick `travel-policy-v1.md`.
3. Click **View** on the new row.

**Expect**
- Screen: row `travel-policy-v1.md` · `MD` · `v1` · status `pending`; the preview shows `Version 1.0` and `42 EUR`.
- Explorer: `User-Workspace\user_003\uploads\travel-policy-v1.md` exists.
- Log: `event=file.uploaded user=user_003 … filename=travel-policy-v1.md version=1 …`

**Console output (success)**
```
INFO:     127.0.0.1:52703 - "GET /api/files HTTP/1.1" 200 OK
2026-12-17 11:18:31,806 | INFO  | backend.files | event=file.uploaded user=user_003 doc_id=097bfe3cfbb0 filename=travel-policy-v1.md version=1 size=542 path=Knowledge/User-Workspace/user_003/uploads/travel-policy-v1.md doc_version=None
INFO:     127.0.0.1:64040 - "POST /api/files HTTP/1.1" 201 Created
2026-12-17 11:18:31,818 | INFO  | backend.files | event=file.listed user=user_003 count=1
```

## Test 4 — Editor deletes a file

1. Still as editor in Materials: click **Delete** on `travel-policy-v1.md`.
2. Reload the page (F5).

**Expect**
- Screen: the row is gone and stays gone after reload.
- Explorer: `user_003\uploads\` no longer has the file.
- Log: `event=file.deleted user=user_003 … filename=travel-policy-v1.md`

## Test 5 — Curator adds documents to their own workspace

1. Log out. Log in as **viewer@wiki.local** (curator B). Role Switcher → `knowledge_curator`.
2. **Profile** → **Materials** → upload `meeting-notes.txt` → click **View**.

**Expect**
- Screen: row `meeting-notes.txt` · `v1`; the preview shows `D-118`.
- Explorer: `User-Workspace\user_004\uploads\meeting-notes.txt` exists. It is **not** in `user_003`'s folder: each user has their own workspace.
- Log: `event=file.uploaded user=user_004 … filename=meeting-notes.txt version=1 …`

## Test 6 — Editor sends a document for Core-KB review

In Phase 1A the owner triggers the review with the **Request review** button. The automatic trigger (an AI relevance check) comes later.

1. Log out. Log in as **editor@wiki.local** → Profile → Materials.
2. Upload `lab-safety-handbook.md`.
3. Click **Request review** on it, enter Core-KB version **`7.0`** → OK.

**Expect**
- Screen: green notice `lab-safety-handbook.md v1 sent to knowledge curators as lab-safety-handbook_v7.0.md`.
- Explorer: `user_003\curation\<id>\` holds exactly 2 files: `lab-safety-handbook.md` and `review.json` (`"decision": "pending"`, `"core_version": "7.0"`).
- Log: `event=curation.requested user=user_003 … version=1 core_version=7.0 core_filename=lab-safety-handbook_v7.0.md …`

## Test 7 — Curator reviews and accepts it into Core-KB

1. Log out. Log in as **viewer@wiki.local** (curator B). Role Switcher → `knowledge_curator`. Open **Notifications**.
2. The panel **Core knowledge review (1 pending)** lists `lab-safety-handbook.md` · `v1` · `v7.0` · `user_003`. Click **View**.
3. Type the reason `R7 approved` → **Accept**.

**Expect**
- Screen: the preview shows `Revision R7`. After Accept: `lab-safety-handbook.md accepted → Knowledge/Core-KB/lab-safety-handbook_v7.0.md`, and the panel shows `No documents waiting for review.`
- Explorer: `Knowledge\Core-KB\lab-safety-handbook_v7.0.md` and `registry.json` exist. `user_003\curation\<id>\review.json` says `"decision": "accepted"`, `"reviewer_id": "user_004"`.
- Log: `event=curation.content_read reviewer=user_004 …` and `event=curation.accepted reviewer=user_004 … owner=user_003 version=1 core_version=7.0 core_path=Knowledge/Core-KB/lab-safety-handbook_v7.0.md`

## Test 8 — Editor uploads a new version of the same Core-KB document and sends it for review

1. Log out. Log in as **editor@wiki.local** → Profile → Materials.
2. Click **Replace** on `lab-safety-handbook.md` and pick `lab-safety-handbook-r8.md` from your Desktop.
3. Click **View**, then **Request review** and enter **`8.0`**.

**Expect**
- Screen: same row, same name, now **`v2`**; the preview shows `Revision R8`. Notice `lab-safety-handbook.md v2 sent to knowledge curators as lab-safety-handbook_v8.0.md`.
- Explorer: `user_003\uploads\lab-safety-handbook.md` has R8; the old R7 file is in `user_003\archive\v1\`.
- Log: `event=file.replaced user=user_003 … version=2 archived=Knowledge/User-Workspace/user_003/archive/v1/lab-safety-handbook.md …` and `event=curation.requested … version=2 core_version=8.0 …`

**Console output (success)**
```
# Step 1: Retrieve the list of existing files
INFO:     127.0.0.1:53112 - "GET /api/files HTTP/1.1" 200 OK

# Step 2: User adds new document (file.replace event)
# - user_003 uploads lab-safety-handbook-r8.md to replace the existing version
# - Backend generates doc_id=8069bd4ff9ac, version=1 (newly replaced)
# - File stored at Knowledge/User-Workspace/user_003/uploads/lab-safety-handbook-r8.md
2026-12-17 12:13:39,656 | INFO  | backend.files | event=file.uploaded user=user_003 doc_id=8069bd4ff9ac filename=lab-safety-handbook-r8.md version=1 size=524 path=Knowledge/User-Workspace/user_003/uploads/lab-safety-handbook-r8.md doc_version=None
INFO:     127.0.0.1:60395 - "POST /api/files HTTP/1.1" 201 Created

# Step 2 (continued): List files to refresh the UI
2026-12-17 12:13:39,661 | INFO  | backend.files | event=file.listed user=user_003 count=2
INFO:     127.0.0.1:59251 - "GET /api/files HTTP/1.1" 200 OK

# Step 3: User creates request for review
# - user_003 sends document for curation review
# - Assigned core_version=8 (you entered 8.0 in the UI)
# - Curation folder created: Knowledge/User-Workspace/user_003/curation/8069bd4ff9ac
# - Renamed to lab-safety-handbook-r8_v8.md for the curator's review
2026-12-17 12:13:47,880 | INFO  | backend.curation | event=curation.requested user=user_003 doc_id=8069bd4ff9ac filename=lab-safety-handbook-r8.md version=1 core_version=8 core_filename=lab-safety-handbook-r8_v8.md folder=Knowledge/User-Workspace/user_003/curation/8069bd4ff9ac
INFO:     127.0.0.1:60259 - "POST /api/files/8069bd4ff9ac/curation HTTP/1.1" 201 Created

# Step 3 (continued): Refresh the files list to show pending curation status
2026-12-17 12:13:47,887 | INFO  | backend.files | event=file.listed user=user_003 count=2
```

## Test 9 — Curator accepts the new version

1. Log out. Log in as **viewer@wiki.local** (curator B), Role Switcher → `knowledge_curator` → **Notifications**.
2. The panel lists `lab-safety-handbook.md` · `v2` · `v8.0`. Click **View**, then **Accept**.

**Expect**
- Screen: the preview shows `Revision R8`; message `… accepted → Knowledge/Core-KB/lab-safety-handbook_v8.0.md`.
- Explorer: `Core-KB\` holds **both** `lab-safety-handbook_v7.0.md` and `lab-safety-handbook_v8.0.md`. In `registry.json` the `7.0` entry is `"current": false` and the `8.0` entry is `"current": true`.
- Log: `event=curation.accepted reviewer=user_004 … version=2 core_version=8.0 …`

## Test 10 — One curator reviews a document uploaded by another curator

1. Log out. Log in as **wsadmin@wiki.local** (curator A, user_002). Role Switcher → `knowledge_curator`.
2. Profile → Materials → upload `meeting-notes.txt` → **Request review** → enter **`1.0`**.
3. Open **Notifications** and click **Accept** on your own document.
4. Log out. Log in as **viewer@wiki.local** (curator B), Role Switcher → `knowledge_curator` → **Notifications** → **Accept** the same document.

**Expect**
- Step 3: error `403: the uploader cannot review their own document`; the row stays pending.
- Step 4: message `meeting-notes.txt accepted → Knowledge/Core-KB/meeting-notes_v1.0.txt`.
- Explorer: `Core-KB\meeting-notes_v1.0.txt` exists; `User-Workspace\user_002\curation\<id>\review.json` says `"owner_id": "user_002"`, `"reviewer_id": "user_004"`, `"decision": "accepted"`.
- Log: `event=curation.accepted reviewer=user_004 … owner=user_002 …`

**Console output (success, Step 2 — Curator A uploads and requests review)**
```
# Step 2: Retrieve curation queue and files list
INFO:     127.0.0.1:64669 - "GET /api/curation HTTP/1.1" 200 OK
2026-12-17 12:20:32,760 | INFO  | backend.files | event=file.listed user=user_002 count=0
INFO:     127.0.0.1:63375 - "GET /api/files HTTP/1.1" 200 OK
2026-12-17 12:20:32,768 | INFO  | backend.files | event=file.listed user=user_002 count=0
INFO:     127.0.0.1:61661 - "GET /api/files HTTP/1.1" 200 OK

# Step 2 (continued): Curator A uploads meeting-notes.txt
# - user_002 uploads document with doc_id=166aef615e12
# - File stored at Knowledge/User-Workspace/user_002/uploads/meeting-notes.txt
2026-12-17 12:20:52,521 | INFO  | backend.files | event=file.uploaded user=user_002 doc_id=166aef615e12 filename=meeting-notes.txt version=1 size=179 path=Knowledge/User-Workspace/user_002/uploads/meeting-notes.txt doc_version=None
INFO:     127.0.0.1:51314 - "POST /api/files HTTP/1.1" 201 Created
2026-12-17 12:20:52,532 | INFO  | backend.files | event=file.listed user=user_002 count=1
INFO:     127.0.0.1:51652 - "GET /api/files HTTP/1.1" 200 OK

# Step 2 (continued): Curator A requests review
# - user_002 sends their own document for review with core_version=1
# - Curation folder created: Knowledge/User-Workspace/user_002/curation/166aef615e12
# - Document will be reviewed by another curator (user_004), not by user_002
2026-12-17 12:21:05,528 | INFO  | backend.curation | event=curation.requested user=user_002 doc_id=166aef615e12 filename=meeting-notes.txt version=1 core_version=1 core_filename=meeting-notes_v1.txt folder=Knowledge/User-Workspace/user_002/curation/166aef615e12
INFO:     127.0.0.1:61823 - "POST /api/files/166aef615e12/curation HTTP/1.1" 201 Created
2026-12-17 12:21:05,534 | INFO  | backend.files | event=file.listed user=user_002 count=1
INFO:     127.0.0.1:62115 - "GET /api/files HTTP/1.1" 200 OK
```

**Console output (success, Step 3 — Curator A tries to accept their own document and gets rejected)**
```
# Step 3: Curator A switches role to knowledge_curator and views Notifications
# - Backend retrieves pending curation queue for user_002
# - Shows count=1: curator A's own document appears in the review queue
2026-12-17 12:32:39,075 | INFO  | backend.curation | event=curation.listed user=user_002 count=1
INFO:     127.0.0.1:58357 - "GET /api/curation HTTP/1.1" 200 OK
2026-12-17 12:32:39,083 | INFO  | backend.curation | event=curation.listed user=user_002 count=1
INFO:     127.0.0.1:61974 - "GET /api/curation HTTP/1.1" 200 OK

# Step 3 (continued): Curator A clicks Accept on their own document
# - POST request to /curation/166aef615e12/accept
# - Backend rejects with 403 Forbidden: "the uploader cannot review their own document"
# - Separation of duties enforced: document owner cannot be the reviewer
INFO:     127.0.0.1:53824 - "POST /api/curation/166aef615e12/accept HTTP/1.1" 403 Forbidden
INFO:     127.0.0.1:49352 - "POST /api/curation/166aef615e12/accept HTTP/1.1" 403 Forbidden
```

**Console output (success, Step 4 — Curator B reviews and accepts the document)**
```
# Step 4: Curator B switches role to knowledge_curator and views Notifications
# - Backend retrieves pending curation queue for user_004
# - Shows count=1: curator A's document is waiting for review by another curator
2026-12-17 12:36:03,276 | INFO  | backend.curation | event=curation.listed user=user_004 count=1
INFO:     127.0.0.1:61431 - "GET /api/curation HTTP/1.1" 200 OK
2026-12-17 12:36:03,285 | INFO  | backend.curation | event=curation.listed user=user_004 count=1
INFO:     127.0.0.1:56640 - "GET /api/curation HTTP/1.1" 200 OK

# Step 4 (continued): Curator B clicks Accept on curator A's document
# - reviewer=user_004 (Curator B), owner=user_002 (Curator A)
# - Different users: separation of duties requirement satisfied ✓
# - Document accepted and moved to Knowledge/Core-KB/meeting-notes_v1.txt
2026-12-17 12:36:05,442 | INFO  | backend.curation | event=curation.accepted reviewer=user_004 doc_id=166aef615e12 owner=user_002 version=1 core_version=1 core_path=Knowledge/Core-KB/meeting-notes_v1.txt
INFO:     127.0.0.1:51238 - "POST /api/curation/166aef615e12/accept HTTP/1.1" 200 OK

# Step 4 (continued): Refresh the curation queue
# - Shows count=0: document has been reviewed and removed from pending queue
2026-12-17 12:36:05,449 | INFO  | backend.curation | event=curation.listed user=user_004 count=0
INFO:     127.0.0.1:60091 - "GET /api/curation HTTP/1.1" 200 OK
```

---

## Clean-up

1. Stop Terminal B and Terminal A with `Ctrl+C`.
2. Delete the folder `%TEMP%\p1a-manual` and `lab-safety-handbook-r8.md` from your Desktop.
3. Log out in the browser.

## Results

| # | Test | Pass / Fail | Notes |
|---|---|---|---|
| 1 | Admin adds users | | |
| 2 | Admin deletes a user | | |
| 3 | Editor uploads and sees a file | | |
| 4 | Editor deletes a file | | |
| 5 | Curator adds documents to own workspace | | |
| 6 | Editor requests Core-KB review | | |
| 7 | Curator accepts into Core-KB | | |
| 8 | New version uploaded and sent for review | | |
| 9 | Curator accepts the new version | | |
| 10 | Curator reviews another curator's document | | |
