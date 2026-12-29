# Fix: Chat of the Previous User Stays on Screen After Switching Accounts

Plan: `fix-chat-state-user-switch`
Milestone: 1 · Follows: [Phase 6 plan](phase-6-integration-use-cases.md) (the chat now shows answers built from private documents)

---

## 1. Symptom

Found by [Phase 4 manual test 3](phase-4-manual-test-guide.md#test-3--each-user-has-a-separate-collection) (each user has a separate collection).

1. Sign in as **bob**, ask "Who is the captain of the MV Quillon?". The answer names Ysolde Marrick, tagged `D1`.
2. Sign out and sign in as **alice** in the same tab.
3. Open **Chat**. Bob's question, Bob's answer and Bob's source badge are still there.
4. Alice asks the same question and gets "I don't know based on the provided documents."

This is a privacy leak, not only a display fault: Alice reads an answer built from Bob's private document.

---

## 2. Root Cause

Chat messages live in React memory in `ChatProvider`, and `ChatProvider` outlives the signed-in user.

- [`App.tsx`](../../../../frontend/lvl2/src/App.tsx) mounts `ChatProvider` above the router, so it is created once per page load.
- [`ChatContext.tsx`](../../../../frontend/lvl2/src/context/ChatContext.tsx) keeps `messages`, `currentSessionId` and `isStreaming` with no record of who they belong to.
- `logout()` in [`AuthContext.tsx`](../../../../frontend/lvl2/src/context/AuthContext.tsx) clears the user and `localStorage`, nothing else.
- Sign out and sign in are client-side route changes. The page never reloads, so the messages survive.

**The backend and AI service are not at fault.** `/api/ask` takes the user from the `X-User-Id` header on every request, sends one question with no history, and retrieval is scoped to that user plus the core knowledge base. Alice's "I don't know" in step 4 is that isolation working.

### 2.1 All paths that leak

Found by reading the code. Only path 1 was observed in the running app.

| # | Path | What the next user sees |
|---|---|---|
| 1 | Sign out → sign in, same tab | All earlier messages and source badges (also in **Metadata**, for messages that carry metadata) |
| 2 | Sign out while an answer is pending | The answer arrives later and is added to the next user's chat |
| 3 | Sign out while an answer is pending | The next user's prompt box stays in the "streaming" state until it returns |
| 4 | Another tab changes the signed-in user (`storage` event) | The first tab shows the new name over the old chat, and keeps the unsent prompt draft |

An open file viewer, lightbox or citation popover is held the same way in `OverlayProvider`. No code opens one today, but it would leak by the same route.

---

## 3. Design

**Tie the lifetime of all per-user UI state to the user id.** Move `ChatProvider` and `OverlayProvider` below the auth guard and give them `key={currentUser.id}`. When the id changes, React discards the whole subtree and builds a fresh one.

| Path | Why it is closed |
|---|---|
| 1 | Signing out unmounts the subtree; the next sign-in mounts an empty one |
| 2 | A late reply calls `setMessages` on the unmounted provider, which React 18 ignores |
| 3 | `isStreaming` starts as `false` in the new provider |
| 4 | The key changes even when the user changes without passing through "signed out"; the prompt box is inside the subtree, so its draft goes too |

Alternatives rejected:

| Option | Why not |
|---|---|
| Call `newSession()` in the Sign Out handler | Covers path 1 only. Misses the `storage` event and late replies |
| Clear messages in a `useEffect` on user change | Renders the old chat once before clearing, and late replies still get in |
| Force a page reload on sign out | Hides the cause, and does nothing for path 4 |
| Key `ChatProvider` where it is now, above the router | Also remounts the router and the login page during sign-in |

Kept on purpose across users, because they are device preferences with no user content: theme, detail level, document display mode.

Out of scope:

- **History** tab and **Profile → History** show the same mock sessions to every user (`mocks/sessions.ts`). This is placeholder data, not another user's chat. It must be scoped per user when real session history is built.
- Keeping each user's chat for when they return. After this fix, signing out discards it.
- Cancelling the pending HTTP request. Its reply is ignored, which is enough here.

---

## 4. Task

| Task | Commit subject | Depends on |
|---|---|---|
| TASK-M1-P6-18 | `fix(frontend): reset chat state when the user changes [TASK-M1-P6-18]` | — |

Paths below are relative to `AI-Harness/`.

### TASK-M1-P6-18 — Reset chat state when the user changes

**Files:** create `frontend/lvl2/src/context/UserSession.tsx`; modify `frontend/lvl2/src/App.tsx` and `frontend/lvl2/src/router.tsx`. `ChatContext.tsx` and `AuthContext.tsx` do not change.

**1. New `src/context/UserSession.tsx`:**

```tsx
import type { ReactNode } from 'react';
import { useAuth } from '@/context/AuthContext';
import { ChatProvider } from '@/context/ChatContext';
import { OverlayProvider } from '@/context/OverlayContext';

export function UserSession({ children }: { children: ReactNode }) {
  const { currentUser } = useAuth();
  // The key remounts everything below on an account switch, so one user's chat cannot reach the next.
  return (
    <ChatProvider key={currentUser?.id}>
      <OverlayProvider>{children}</OverlayProvider>
    </ChatProvider>
  );
}
```

**2. `src/App.tsx`:** remove `ChatProvider` and `OverlayProvider` and their imports.

```tsx
    <ThemeProvider>
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
    </ThemeProvider>
```

**3. `src/router.tsx`:** import `UserSession` and wrap the layout route.

```tsx
    element: <AuthGuard><UserSession><CommonPage /></UserSession></AuthGuard>,
```

Every `useChat()` caller (`PromptPanel`, `ResponseContentView`, `SessionHistoryView`, `ResponseMetadataView`) is rendered under this route, so none loses its provider. The chat still survives moving between tabs, because the layout route stays mounted.

**Acceptance:**

- `npm run build` succeeds in `frontend/lvl2`. (The type check passed on the unchanged code when this plan was written.)
- The manual test in section 5 passes.
- No automated test: M1 has no frontend test runner ([Phase 0, decision X12](phase-0-architecture-environment.md)).

---

## 5. Manual Test

Run [Phase 4 manual test 3](phase-4-manual-test-guide.md#test-3--each-user-has-a-separate-collection), the test that found the bug. With the fix, when **alice** signs in after **bob**, **Chat** shows "Start a conversation" with nothing from Bob, before Alice asks anything.

It covers path 1 of section 2.1 only.
