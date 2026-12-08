# Implementation Plan: frontend-lvl2-prototype

**Objective:** Build a complete React SPA implementing all FE-01 through FE-13 requirements, running against a mocked knowledge base with realistic data. Replaces the Lvl1 static HTML+JS frontend entirely (FE-00).

**Tech stack:** React 18 + Vite + React Router v6 + CSS Modules/custom properties. No external UI framework — hand-crafted components per design tokens (FE-11). Mermaid.js for diagrams, highlight.js for code, marked for Markdown.

---

## Tasks

### Phase 1 — Foundation (all parallel)

```
TASK-01: Scaffold React + Vite project
  Objective    : Create the frontend/lvl2/ project with Vite, React 18, React Router, TypeScript.
  Files        : frontend/lvl2/package.json, vite.config.ts, tsconfig.json, src/main.tsx, src/App.tsx, index.html
  Changes      : Initialize Vite React-TS template. Configure path aliases (@/). Add dependencies:
                 react-router-dom, marked, highlight.js, mermaid. Configure dev server proxy for /api.
  Tests        : App renders without errors. Dev server starts on port 5173.
  Dependencies : none
  Parallel     : yes
```

```
TASK-02: Design tokens and shared theme system (FE-11)
  Objective    : Implement the full design token system as CSS custom properties with light/dark mode support.
  Files        : frontend/lvl2/src/styles/tokens.css, frontend/lvl2/src/styles/global.css,
                 frontend/lvl2/src/styles/animations.css, frontend/lvl2/src/hooks/useTheme.ts,
                 frontend/lvl2/src/context/ThemeContext.tsx
  Changes      : Define all tokens from FE-11 (§11.1–§11.5): brand tricolor, core tokens, semantic colors,
                 typography, spacing, animation tokens, breakpoints. Implement prefers-reduced-motion
                 media query. Dark mode via body.dark class + CSS custom property overrides.
                 Brand gradient bar component (FE-C04): 4px --brand-gradient stripe.
  Tests        : Tokens render correctly in both light/dark mode. Reduced motion disables animations.
  Dependencies : none
  Parallel     : yes
```

```
TASK-03: Mock data layer and knowledge base documents (FE-13)
  Objective    : Create mock knowledge documents, mock API service, and mock user/auth data.
  Files        : frontend/lvl2/src/mocks/knowledge/*.json (10+ documents),
                 frontend/lvl2/src/mocks/api.ts, frontend/lvl2/src/mocks/users.ts,
                 frontend/lvl2/src/mocks/tips.ts, frontend/lvl2/src/mocks/sessions.ts,
                 frontend/lvl2/src/types/index.ts
  Changes      : Create 10+ mock documents covering PDF/DOCX/TXT formats with varied content
                 (tables, code, diagrams, citations). At least 2 docs with version history.
                 Mock API endpoints: GET /api/documents, GET /api/documents/:id,
                 GET /api/chat/query (with SSE streaming simulation), GET /api/session/:id,
                 GET /api/tips, GET /api/user. 4 mock users (system_admin, workspace_admin,
                 editor, viewer). TypeScript interfaces for Document, User, ChatMessage,
                 Session, Notification, etc.
  Tests        : All mock endpoints return valid data. Streaming simulation delivers tokens.
  Dependencies : none
  Parallel     : yes
```

### Phase 2 — Core Shell (sequential, depends on Phase 1)

```
TASK-04: LoginPage with flashlight animation (FE-05, FE-C01, FE-10.5, §10.5.1)
  Objective    : Build the LoginPage with day/night mode, flashlight beam, password reveal,
                 owl mascot, and glassmorphism card. Adapts reference implementation.
  Files        : frontend/lvl2/src/pages/LoginPage.tsx, frontend/lvl2/src/pages/LoginPage.module.css,
                 frontend/lvl2/src/components/login/FlashlightBeam.tsx,
                 frontend/lvl2/src/components/login/PasswordReveal.tsx,
                 frontend/lvl2/src/components/login/OwlMascot.tsx,
                 frontend/lvl2/src/components/login/ScenePanel.tsx,
                 frontend/lvl2/src/components/login/LoginForm.tsx,
                 frontend/lvl2/src/assets/images/ (SVG assets copied from reference)
  Changes      : Port flashlight-login/demo/ to React components. Integrate with design tokens.
                 Map reference colors to FE-11 tokens per §10.5.1 integration table.
                 Day mode default, eye toggle activates night mode (700ms transition).
                 Beam: fixed-origin cone tracking pointermove, getLightLevel function per spec.
                 Password reveal: per-character --lit CSS property.
                 Owl: gaze tracking, breathing/blinking animations when lit.
                 Glassmorphism card: day/night CSS per §10.5.1.
                 Login form: email, password, Sign In, OAuth stubs, forgot/register links.
                 Mock auth: validate against mock users, store JWT-like token in state.
                 Responsive: 2-col desktop, stacked mobile (<640px).
                 Reduced motion: instant transitions, no owl animations.
  Tests        : LoginPage renders. Night mode toggles. Beam tracks pointer. Auth redirects to CommonPage.
  Dependencies : TASK-01, TASK-02, TASK-03
  Parallel     : no (gateway to TASK-05)
```

```
TASK-05: CommonPage layout, Router, and Auth guard (FE-12, FE-C02, FE-C03)
  Objective    : Build the main application shell with header, vertical tab bar, content area,
                 and prompt panel slot. Set up routing and auth guard.
  Files        : frontend/lvl2/src/pages/CommonPage.tsx, frontend/lvl2/src/pages/CommonPage.module.css,
                 frontend/lvl2/src/components/common/HeaderPanel.tsx,
                 frontend/lvl2/src/components/common/VerticalTabBar.tsx,
                 frontend/lvl2/src/components/common/BrandGradientBar.tsx,
                 frontend/lvl2/src/context/AuthContext.tsx,
                 frontend/lvl2/src/router.tsx
  Changes      : CommonPage layout: brand gradient bar (4px top), header panel (56-64px, logo left,
                 avatar/logout right), vertical tab bar (56-64px left, icon-only with tooltips),
                 main content area (renders active tab view via Outlet), prompt panel slot (bottom).
                 Tab bar icons per FE-12 mapping: Home, Chat, History, Metadata, Documents,
                 Profile, Notifications, Admin. Active indicator: 3px left-edge --color-accent bar.
                 Role-conditional: Admin hidden for non-admin, Metadata hidden for viewer.
                 Notifications badge: unread count.
                 Router: /login → LoginPage, / → CommonPage (guarded), nested routes for each tab view.
                 Auth guard: redirect to /login if no session.
                 Responsive: mobile bottom tab bar, tablet narrow rail.
                 Tab switch animation: crossfade 150ms.
  Tests        : CommonPage renders with all persistent components. Tab switching works. Auth guard redirects.
  Dependencies : TASK-04 (auth flow), TASK-02
  Parallel     : no (gateway to Phase 3)
```

### Phase 3 — Tab Views (parallel, all depend on TASK-05)

```
TASK-06: Welcome TabView with Z-depth carousel (FE-01, FE-10 §10.1)
  Objective    : Build the Welcome view with greeting, tip-of-the-day, suggested reads carousel,
                 and quick-access navigation.
  Files        : frontend/lvl2/src/views/WelcomeView.tsx, frontend/lvl2/src/views/WelcomeView.module.css,
                 frontend/lvl2/src/components/welcome/TipCard.tsx,
                 frontend/lvl2/src/components/welcome/SuggestedReadsCarousel.tsx,
                 frontend/lvl2/src/components/welcome/QuickAccessNav.tsx
  Changes      : Greeting banner with user display name and date/time.
                 Tip of the day card from mock API.
                 Z-depth carousel per §10.1: 5 items, center active with detail panel,
                 ±1 at 65% scale, ±2 at 45% mostly clipped. CSS perspective 1000px,
                 translateZ depth, no Y-axis rotation. Pointer drag interaction with
                 momentum flick. Progress indicator (01 ——— 10 format). Detail panel:
                 title, summary, trust badge, CTA. Auto-play 6s paused on hover.
                 Keyboard: ArrowLeft/ArrowRight. Drag threshold 80px.
                 Click-to-detail: scale feedback + navigate to Document Browser.
                 Quick-access buttons: Chat, Documents, Profile.
                 Reduced motion: flat crossfade, no 3D transforms.
                 Responsive: 3 items tablet, 1 item mobile.
  Tests        : Carousel renders 5 items. Drag advances carousel. Detail panel updates.
  Dependencies : TASK-05, TASK-03
  Parallel     : yes
```

```
TASK-07: Response Content TabView with streaming (FE-02.1, FE-02.4, FE-10 §10.2)
  Objective    : Build the chat response view with rich content rendering and streaming display.
  Files        : frontend/lvl2/src/views/ResponseContentView.tsx,
                 frontend/lvl2/src/views/ResponseContentView.module.css,
                 frontend/lvl2/src/components/chat/MessageBubble.tsx,
                 frontend/lvl2/src/components/chat/RichRenderer.tsx,
                 frontend/lvl2/src/components/chat/StreamingCursor.tsx,
                 frontend/lvl2/src/components/chat/CitationBadge.tsx,
                 frontend/lvl2/src/components/chat/FileCard.tsx,
                 frontend/lvl2/src/context/ChatContext.tsx
  Changes      : Rich renderer supporting: plain text, Markdown (marked), code blocks (highlight.js
                 with language label, line numbers >5 lines, copy button), inline code, images
                 (click → lightbox FE-C05), Mermaid/PlantUML diagrams (inline SVG, fallback to code),
                 styled tables (alternating rows, horizontal scroll), citation badges ([K1] [D1] [W1]
                 → popover FE-C06), file cards (→ FE-07 overlay).
                 Streaming: token-by-token display via mock SSE, blinking cursor, progressive
                 Markdown rendering, cancel support with "Cancelled" label.
                 Chat context: manages messages, active session, streaming state.
                 Animation: slide-in from right (from Welcome), fade-in otherwise.
  Tests        : Messages render with all content types. Streaming simulation works. Citations clickable.
  Dependencies : TASK-05, TASK-03
  Parallel     : yes
```

```
TASK-08: Session History + Response Metadata TabViews (FE-02.2, FE-02.3)
  Objective    : Build the session history list and response metadata views.
  Files        : frontend/lvl2/src/views/SessionHistoryView.tsx,
                 frontend/lvl2/src/views/SessionHistoryView.module.css,
                 frontend/lvl2/src/views/ResponseMetadataView.tsx,
                 frontend/lvl2/src/views/ResponseMetadataView.module.css
  Changes      : Session History: full-panel list of past sessions (title from first question,
                 date, message count), click to reload conversation in chat, context indicator
                 badge, "New Chat" button.
                 Response Metadata: trust level badge (high/medium/low color-coded), confidence
                 indicator, source summary (count + type breakdown), detail level label,
                 token usage (visible to editor+). Per-response detail cards.
  Tests        : Session list loads from mock data. Click loads session. Metadata displays correctly.
  Dependencies : TASK-05, TASK-03, TASK-07 (chat context)
  Parallel     : yes (but after TASK-07 starts for shared ChatContext)
```

```
TASK-09: Document Browser with Grid + Cascade views (FE-04, FE-10 §10.4, §10.4.1)
  Objective    : Build the document browser with list, preview, version selector, and both
                 display modes (Grid + Cascade).
  Files        : frontend/lvl2/src/views/DocumentBrowserView.tsx,
                 frontend/lvl2/src/views/DocumentBrowserView.module.css,
                 frontend/lvl2/src/components/documents/DocumentCard.tsx,
                 frontend/lvl2/src/components/documents/GridView.tsx,
                 frontend/lvl2/src/components/documents/CascadeView.tsx,
                 frontend/lvl2/src/components/documents/DocumentPreview.tsx,
                 frontend/lvl2/src/components/documents/VersionSelector.tsx,
                 frontend/lvl2/src/components/documents/VersionDiff.tsx,
                 frontend/lvl2/src/components/documents/DocumentMetadata.tsx,
                 frontend/lvl2/src/components/documents/DisplayModeToggle.tsx
  Changes      : Document list panel: searchable, filterable (format, date, trust, source, version
                 status), sortable. Display mode toggle (segmented control, persisted in localStorage).
                 Grid View (default): responsive tile grid (3-col desktop, 2 tablet, 1 mobile),
                 CSS Grid auto-fill minmax(280px, 1fr), 4:3 cards with preview thumbnail,
                 hover elevation, click press animation. Card enter: staggered fade+slide-up.
                 Cascade View: 3D cascading stack, 5 cards, perspective 1200px, preserve-3d,
                 rotateY(-5deg), geometry per spec table. Auto-cycle 4s: exit-front (slide left
                 fade), advance (interpolate positions), enter-back (fade in), settle bounce.
                 Hover: highlight + wiggle animation (500ms, ±1.5°). Click non-front: animate
                 to front. Mouse wheel + keyboard navigation. Dot indicator.
                 Mode switch: FLIP animation (500ms, 30ms stagger).
                 Document preview: same rich renderer as FE-02.1.
                 Version selector: dropdown for versioned docs.
                 Version diff: side-by-side, additions green, removals red.
                 Document metadata: collapsible sidebar.
                 Trust badge: level 1-5 color coded.
                 Responsive: cascade 3 cards tablet, unavailable mobile (force grid).
                 Reduced motion: flat crossfade, no 3D, no wiggle.
  Tests        : Grid renders documents. Cascade animates. Mode switch works. Version diff renders.
  Dependencies : TASK-05, TASK-03
  Parallel     : yes
```

```
TASK-10: Prompt Input Component (FE-03, FE-10 §10.3)
  Objective    : Build the persistent prompt panel at the bottom of CommonPage.
  Files        : frontend/lvl2/src/components/common/PromptPanel.tsx,
                 frontend/lvl2/src/components/common/PromptPanel.module.css
  Changes      : Multi-line textarea with auto-resize (max 50vh, then scroll).
                 Send button (Enter to submit, Shift+Enter for newline). Send pulse on hover.
                 Cancel button (visible during processing, hidden when idle).
                 Loading indicator: animated dots replacing send button during processing.
                 Detail level selector: Concise/Standard/Report dropdown, persists last choice.
                 Attachment button: file picker, visible to editor+ only (role-based).
                 Token estimate counter (optional).
                 Submitting auto-switches to Response Content TabView.
  Tests        : Textarea auto-resizes. Send submits. Cancel appears during streaming. Detail level persists.
  Dependencies : TASK-05, TASK-07 (ChatContext)
  Parallel     : yes
```

### Phase 4 — Remaining Views (parallel, depend on TASK-05)

```
TASK-11: Profile TabView with sub-tabs (FE-06, FE-06.1, FE-06.2, FE-06.3, FE-10 §10.6)
  Objective    : Build the Profile view with Materials, History, and Settings sub-tabs.
  Files        : frontend/lvl2/src/views/ProfileView.tsx,
                 frontend/lvl2/src/views/ProfileView.module.css,
                 frontend/lvl2/src/components/profile/MaterialsTab.tsx,
                 frontend/lvl2/src/components/profile/HistoryTab.tsx,
                 frontend/lvl2/src/components/profile/SettingsTab.tsx
  Changes      : Profile view with horizontal sub-tab headers.
                 Materials (editor+): document list (name, format, size, date, status), upload
                 drag-and-drop zone, storage indicator.
                 History (all roles): past questions list with search/filter/export.
                 Settings (all roles): display name, avatar, theme toggle (light/dark/system),
                 default detail level, notification prefs, language placeholder.
                 Sub-tab switch: horizontal slide 250ms.
                 Avatar click in header also navigates here.
  Tests        : Sub-tabs switch. Materials shows upload zone. Settings theme toggle works.
  Dependencies : TASK-05, TASK-03
  Parallel     : yes
```

```
TASK-12: Notifications + System Management TabViews (FE-06.4, FE-06.5)
  Objective    : Build the Notifications center and Admin panel as standalone tab views.
  Files        : frontend/lvl2/src/views/NotificationsView.tsx,
                 frontend/lvl2/src/views/NotificationsView.module.css,
                 frontend/lvl2/src/views/SystemManagementView.tsx,
                 frontend/lvl2/src/views/SystemManagementView.module.css,
                 frontend/lvl2/src/components/admin/UserTable.tsx,
                 frontend/lvl2/src/components/admin/SystemStats.tsx,
                 frontend/lvl2/src/components/admin/ConfigPanel.tsx
  Changes      : Notifications: role-filtered notification list from mock data, icon+title+body+
                 timestamp+read indicator, mark read/all read, click navigates to relevant view.
                 Unread badge on 🔔 tab icon.
                 System Management (system_admin full, workspace_admin user mgmt only):
                 User table (name, email, role badge, dates, status, actions: add/deactivate/change role).
                 System stats (system_admin): user counts, active sessions, login graph (simple
                 bar chart), traffic stats, LLM cost summary — all from mock data.
                 Configuration (system_admin): guardrail toggles, budget config, feature flags.
  Tests        : Notifications filter by role. Admin panel sections visible per role. User table renders.
  Dependencies : TASK-05, TASK-03
  Parallel     : yes
```

```
TASK-13: File Viewer Overlay + Lightbox + Citation Popover (FE-07, FE-C05, FE-C06, FE-10 §10.7)
  Objective    : Build the three overlay/popover components used across views.
  Files        : frontend/lvl2/src/components/overlays/FileViewerOverlay.tsx,
                 frontend/lvl2/src/components/overlays/FileViewerOverlay.module.css,
                 frontend/lvl2/src/components/overlays/LightboxOverlay.tsx,
                 frontend/lvl2/src/components/overlays/LightboxOverlay.module.css,
                 frontend/lvl2/src/components/overlays/CitationPopover.tsx,
                 frontend/lvl2/src/components/overlays/CitationPopover.module.css
  Changes      : File Viewer (FE-07): full-viewport overlay, slide-in from right (500ms),
                 top bar (filename, type icon, download, copy, close), rich content renderer,
                 vertical scroll with scroll-to-top button. Keyboard: Escape to close.
                 Lightbox (FE-C05): full-viewport image overlay, zoom in/out/fit, pan via drag,
                 Escape to close, +/− keys, pinch-to-zoom on touch. Backdrop dims.
                 Citation Popover (FE-C06): click on [K1]/[D1]/[W1] badge opens popover with
                 cited passage excerpt, document title, source type, trust badge, link to
                 Document Browser.
  Tests        : File viewer opens/closes with animation. Lightbox zoom works. Citation popover shows content.
  Dependencies : TASK-05, TASK-07 (rich renderer)
  Parallel     : yes
```

### Phase 5 — Integration (sequential, depends on Phase 3+4)

```
TASK-14: Role-based visibility integration (FE-08)
  Objective    : Wire up role-based visibility rules across all components.
  Files        : frontend/lvl2/src/hooks/useRoleVisibility.ts,
                 frontend/lvl2/src/components/common/RoleGate.tsx
                 (+ edits to VerticalTabBar, PromptPanel, ProfileView, SystemManagementView, etc.)
  Changes      : RoleGate component: wraps children, renders only if current user's role
                 is in the allowed list. useRoleVisibility hook reads role from AuthContext.
                 Apply per FE-08 visibility matrix:
                 - Admin tab: system_admin, workspace_admin only
                 - Metadata tab: hidden for viewer
                 - Attachment button: hidden for viewer
                 - Token usage: hidden for viewer
                 - Materials sub-tab: hidden for viewer
                 - System Management sections: system_admin full, workspace_admin user mgmt only
                 Mock profile view includes role switcher for testing.
  Tests        : Viewer cannot see Admin tab. Switching mock role shows/hides elements correctly.
  Dependencies : TASK-05, TASK-10, TASK-11, TASK-12
  Parallel     : no
```

```
TASK-15: End-to-end integration and smoke test (FE-09, FE-13 acceptance)
  Objective    : Wire all trigger mechanisms, verify all navigation flows, ensure all
                 acceptance criteria from FE-13 are met.
  Files        : frontend/lvl2/src/router.tsx (final routes),
                 frontend/lvl2/src/App.tsx (final integration)
  Changes      : Verify all trigger mechanisms per FE-09 (§9.1–§9.9):
                 - Login → Welcome on auth success
                 - Tab bar switches all views
                 - Prompt submit auto-switches to Response Content
                 - Session click loads conversation
                 - File card click opens File Viewer
                 - Avatar click opens Profile
                 - Escape closes overlays
                 Final smoke test of all FE-13 acceptance criteria.
  Tests        : All 7 FE-13 acceptance criteria pass. Full navigation flow works end-to-end.
  Dependencies : all previous tasks
  Parallel     : no
```

---

## Execution Order

```
Phase 1:  TASK-01 ║ TASK-02 ║ TASK-03        (parallel)
Phase 2:  TASK-04 → TASK-05                   (sequential)
Phase 3:  TASK-06 ║ TASK-07 ║ TASK-09 ║ TASK-10  (parallel)
          TASK-08                               (after TASK-07 starts)
Phase 4:  TASK-11 ║ TASK-12 ║ TASK-13         (parallel, with Phase 3)
Phase 5:  TASK-14 → TASK-15                   (sequential, after all)
```

## Notes

- All mock documents go in `frontend/lvl2/src/mocks/knowledge/`
- The Lvl1 `frontend/index.html` + `frontend/app.js` remain untouched (FE-00 is explicit removal, tracked separately)
- Flashlight SVG assets are copied from the reference implementation at `Websites-Templates/flashlight-login/demo/images/`
- The cascade view's 3D geometry values are exact as specified in FE-04.3
- All animation durations use design token CSS variables, not hardcoded values
