const API_BASE_URL = "http://localhost:8001/api";

const state = {
  workspaceId: "project_alpha_v2",
  selectedProcess: "SYS.2",
  selectedDocId: "",        // Rỗng là tìm tất cả, có ID là tìm đích danh 1 file
  selectedDocName: "Tất cả tài liệu",
  file: null,
  loading: false,
};

const els = {
  workspaceId: document.getElementById("workspaceId"),
  processSelect: document.getElementById("processSelect"),
  currentProcLabel: document.getElementById("currentProcLabel"),
  docListContainer: document.getElementById("docListContainer"),
  uploadTargetProcess: document.getElementById("uploadTargetProcess"),
  uploadForm: document.getElementById("uploadForm"),
  fileInput: document.getElementById("fileInput"),
  uploadBtn: document.getElementById("uploadBtn"),
  uploadStatus: document.getElementById("uploadStatus"),
  headerProcess: document.getElementById("headerProcess"),
  headerWorkspace: document.getElementById("headerWorkspace"),
  chat: document.getElementById("chat"),
  emptyState: document.getElementById("emptyState"),
  chatForm: document.getElementById("chatForm"),
  question: document.getElementById("question"),
  sendBtn: document.getElementById("sendBtn"),
};

// 1. Tải danh sách tài liệu từ Backend
async function fetchWorkspaceFiles() {
  try {
    const res = await fetch(`${API_BASE_URL}/files?workspace_id=${state.workspaceId}`);
    if (!res.ok) return [];
    return await res.json();
  } catch (err) {
    console.error("Lỗi khi tải danh sách file:", err);
    return [];
  }
}

// 2. Render danh sách tài liệu theo Process đang chọn
async function renderDocMenu() {
  els.currentProcLabel.textContent = state.selectedProcess;
  els.uploadTargetProcess.textContent = state.selectedProcess;
  if (els.headerProcess) els.headerProcess.textContent = `${state.selectedProcess} > ${state.selectedDocName}`;

  const allFiles = await fetchWorkspaceFiles();
  const processFiles = allFiles.filter(f => !f.process_id || f.process_id === state.selectedProcess);

  els.docListContainer.innerHTML = "";

  // Mục "Tất cả tài liệu"
  const allItem = document.createElement("div");
  allItem.className = `doc-item ${state.selectedDocId === "" ? "active" : ""}`;
  allItem.innerHTML = `🌐 <span>Tất cả tài liệu (${processFiles.length})</span>`;
  allItem.addEventListener("click", () => {
    state.selectedDocId = "";
    state.selectedDocName = "Tất cả tài liệu";
    renderDocMenu();
  });
  els.docListContainer.appendChild(allItem);

  // Danh sách các file riêng lẻ
  if (processFiles.length === 0) {
    const emptyNotice = document.createElement("div");
    emptyNotice.className = "doc-empty";
    emptyNotice.textContent = "Chưa có tài liệu nào.";
    els.docListContainer.appendChild(emptyNotice);
    return;
  }

  for (const file of processFiles) {
    const item = document.createElement("div");
    item.className = `doc-item ${state.selectedDocId === file.file_id ? "active" : ""}`;
    item.innerHTML = `📄 <span title="${file.original_filename}">${file.original_filename}</span>`;
    item.addEventListener("click", () => {
      state.selectedDocId = file.file_id;
      state.selectedDocName = file.original_filename;
      renderDocMenu();
    });
    els.docListContainer.appendChild(item);
  }
}

// Lắng nghe đổi Process trong dropdown
els.processSelect.addEventListener("change", (e) => {
  state.selectedProcess = e.target.value;
  state.selectedDocId = "";
  state.selectedDocName = "Tất cả tài liệu";
  renderDocMenu();
});

els.workspaceId.addEventListener("input", (e) => {
  state.workspaceId = e.target.value;
  if (els.headerWorkspace) els.headerWorkspace.textContent = state.workspaceId;
  renderDocMenu();
});

els.fileInput.addEventListener("change", (e) => {
  state.file = e.target.files?.[0] || null;
  els.uploadBtn.style.display = state.file ? "block" : "none";
});

// Upload Document
els.uploadForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.file) return;
  els.uploadStatus.textContent = "Đang tải lên và kiểm tra...";
  try {
    const formData = new FormData();
    formData.append("workspace_id", state.workspaceId);
    formData.append("process_id", state.selectedProcess);
    formData.append("file", state.file);

    const res = await fetch(`${API_BASE_URL}/upload`, { method: "POST", body: formData });
    const data = await res.json();

    if (data.chunk_count === 0 && data.warnings?.length > 0) {
      els.uploadStatus.textContent = `⚠️ ${data.warnings[0]}`;
    } else {
      els.uploadStatus.textContent = `✅ Thành công! Đã lưu ${data.chunk_count} chunks từ file ${data.original_filename}`;
    }

    state.file = null;
    els.fileInput.value = "";
    els.uploadBtn.style.display = "none";
    await renderDocMenu(); // Cập nhật lại danh sách file ngay lập tức
  } catch (err) {
    els.uploadStatus.textContent = err.message || "Lỗi tải lên tài liệu.";
  }
});

// Truy vấn AI (kèm doc_id nếu được chọn)
async function queryWorkspace(question) {
  const payload = {
    workspace_id: state.workspaceId,
    question,
    process_id: state.selectedProcess,
    doc_id: state.selectedDocId || null, // <--- LỌC ĐÍCH DANH FILE
    mode: "general",
    k: 8,
  };

  const res = await fetch(`${API_BASE_URL}/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    const detail = await res.json().catch(() => null);
    throw new Error(detail?.detail || "Lỗi khi truy vấn AI");
  }
  return res.json();
}

// --- Citation UI (TASK-404) ------------------------------------------------

const CITATION_PREVIEW_COUNT = 3;
let citationMsgCounter = 0;

function chunkTypeIcon(chunkType) {
  switch (chunkType) {
    case "table": return "📊";
    case "diagram": return "🖼️";
    case "text": return "📝";
    default: return "📄";
  }
}

// Splits the answer on "[n]" and turns markers that match a known source
// label into a clickable badge; unknown markers are left as plain text.
function renderAnswerWithInlineCitations(container, text, sourcesByLabel, msgId) {
  const re = /\[(\d+)\]/g;
  let lastIndex = 0;
  let match;
  while ((match = re.exec(text)) !== null) {
    if (match.index > lastIndex) {
      container.appendChild(document.createTextNode(text.slice(lastIndex, match.index)));
    }
    const label = Number(match[1]);
    const src = sourcesByLabel.get(label);
    if (src) {
      const badge = document.createElement("button");
      badge.type = "button";
      badge.className = "cite-badge";
      badge.textContent = match[1];
      badge.title = src.source_filename;
      badge.addEventListener("click", () => focusCitationCard(msgId, label));
      container.appendChild(badge);
    } else {
      container.appendChild(document.createTextNode(match[0]));
    }
    lastIndex = re.lastIndex;
  }
  container.appendChild(document.createTextNode(text.slice(lastIndex)));
}

function toggleCitationCard(card) {
  const body = card.querySelector(".citation-card-body");
  const chevron = card.querySelector(".citation-chevron");
  const willExpand = body.hidden;
  body.hidden = !willExpand;
  card.setAttribute("aria-expanded", String(willExpand));
  if (chevron) chevron.textContent = willExpand ? "▾" : "▸";
}

function focusCitationCard(msgId, label) {
  const card = document.getElementById(`citation-${msgId}-${label}`);
  if (!card) return;
  card.scrollIntoView({ behavior: "smooth", block: "center" });
  if (card.querySelector(".citation-card-body").hidden) toggleCitationCard(card);
  card.classList.add("flash");
  setTimeout(() => card.classList.remove("flash"), 1200);
}

function buildCitationCard(src, msgId, maxScore) {
  const card = document.createElement("div");
  card.className = "citation-card";
  card.id = `citation-${msgId}-${src.label}`;
  card.setAttribute("aria-expanded", "false");

  const header = document.createElement("button");
  header.type = "button";
  header.className = "citation-card-header";
  header.addEventListener("click", () => toggleCitationCard(card));

  const badge = document.createElement("span");
  badge.className = "citation-card-badge";
  badge.textContent = `[${src.label}]`;

  const icon = document.createElement("span");
  icon.className = "citation-card-icon";
  icon.textContent = chunkTypeIcon(src.chunk_type);
  icon.title = src.chunk_type;

  const meta = document.createElement("span");
  meta.className = "citation-card-meta";
  const name = document.createElement("span");
  name.className = "citation-card-name";
  name.textContent = src.source_filename;
  name.title = src.source_filename;
  const loc = document.createElement("span");
  loc.className = "citation-card-loc";
  loc.textContent = src.heading_path || "Không có vị trí cụ thể";
  meta.appendChild(name);
  meta.appendChild(loc);

  const scoreWrap = document.createElement("span");
  scoreWrap.className = "citation-card-score";
  const pct = maxScore > 0 ? Math.max(4, Math.round((src.score / maxScore) * 100)) : 0;
  const scoreBar = document.createElement("span");
  scoreBar.className = "score-bar";
  const scoreFill = document.createElement("span");
  scoreFill.className = "score-fill";
  scoreFill.style.width = `${pct}%`;
  scoreBar.appendChild(scoreFill);
  const scoreLabel = document.createElement("span");
  scoreLabel.className = "score-label";
  scoreLabel.textContent = src.score.toFixed(3);
  scoreWrap.appendChild(scoreBar);
  scoreWrap.appendChild(scoreLabel);

  const chevron = document.createElement("span");
  chevron.className = "citation-chevron";
  chevron.textContent = "▸";

  header.append(badge, icon, meta, scoreWrap, chevron);

  const body = document.createElement("div");
  body.className = "citation-card-body";
  body.hidden = true;
  const excerpt = document.createElement("p");
  excerpt.className = "citation-card-excerpt";
  excerpt.textContent = src.text;
  body.appendChild(excerpt);

  card.append(header, body);
  return card;
}

function buildCitationList(sources, msgId) {
  const wrap = document.createElement("div");
  wrap.className = "citation-list";

  const titleRow = document.createElement("div");
  titleRow.className = "citation-list-title";
  titleRow.textContent = `📚 Nguồn tham khảo (${sources.length})`;
  wrap.appendChild(titleRow);

  const cardsEl = document.createElement("div");
  cardsEl.className = "citation-cards";
  wrap.appendChild(cardsEl);

  const maxScore = Math.max(...sources.map((s) => s.score), 0);
  const visible = sources.slice(0, CITATION_PREVIEW_COUNT);
  const hidden = sources.slice(CITATION_PREVIEW_COUNT);

  for (const src of visible) cardsEl.appendChild(buildCitationCard(src, msgId, maxScore));

  if (hidden.length > 0) {
    const moreBtn = document.createElement("button");
    moreBtn.type = "button";
    moreBtn.className = "citation-more-btn";
    moreBtn.textContent = `Xem thêm ${hidden.length} nguồn`;
    let expanded = false;
    moreBtn.addEventListener("click", () => {
      expanded = !expanded;
      if (expanded) {
        for (const src of hidden) cardsEl.appendChild(buildCitationCard(src, msgId, maxScore));
        moreBtn.textContent = "Thu gọn";
      } else {
        for (const src of hidden) {
          document.getElementById(`citation-${msgId}-${src.label}`)?.remove();
        }
        moreBtn.textContent = `Xem thêm ${hidden.length} nguồn`;
      }
    });
    wrap.appendChild(moreBtn);
  }

  return wrap;
}

function addMessage(role, content, sources, grounded = true, citationIssues = []) {
  if (els.emptyState) els.emptyState.style.display = "none";

  const row = document.createElement("div");
  row.className = `msg-row ${role}`;
  const bubble = document.createElement("div");
  bubble.className = "bubble";

  if (role === "assistant") {
    const status = document.createElement("div");
    status.className = `grounding-status ${grounded ? "ok" : "warn"}`;
    status.textContent = grounded ? "Grounded" : "Needs review";
    bubble.appendChild(status);

    if (!grounded && sources && sources.length > 0) {
      const warning = document.createElement("div");
      warning.className = "grounding-warning";
      warning.textContent = citationIssues.length > 0
        ? `⚠️ Grounding warning: ${citationIssues[0]}`
        : "⚠️ Grounding warning: answer is not properly cited to the retrieved evidence.";
      bubble.appendChild(warning);
    }
  }

  const contentDiv = document.createElement("div");
  contentDiv.className = "msg-content";

  if (sources && sources.length > 0) {
    const answerPanel = document.createElement("div");
    answerPanel.className = "answer-panel";

    const answerLabel = document.createElement("div");
    answerLabel.className = "answer-label";
    answerLabel.textContent = "Answer";
    answerPanel.appendChild(answerLabel);

    const answerBody = document.createElement("div");
    answerBody.className = `answer-body ${grounded ? "" : "needs-review"}`.trim();
    citationMsgCounter += 1;
    const msgId = citationMsgCounter;
    const sourcesByLabel = new Map(sources.map((s) => [s.label, s]));
    renderAnswerWithInlineCitations(answerBody, content, sourcesByLabel, msgId);
    answerPanel.appendChild(answerBody);

    const evidencePanel = document.createElement("div");
    evidencePanel.className = "evidence-panel";
    const citationList = buildCitationList(sources, msgId);
    const titleRow = citationList.querySelector(".citation-list-title");
    if (titleRow) {
      const tag = document.createElement("span");
      tag.className = `citation-status-tag ${grounded ? "" : "warn"}`.trim();
      tag.textContent = grounded ? "Valid citations" : "Needs review";
      titleRow.appendChild(tag);
    }

    const actions = document.createElement("div");
    actions.className = "evidence-actions";
    const expandBtn = document.createElement("button");
    expandBtn.type = "button";
    expandBtn.className = "expand-all-btn";
    expandBtn.textContent = "Expand all";
    expandBtn.addEventListener("click", () => {
      const cards = citationList.querySelectorAll(".citation-card");
      cards.forEach((card) => {
        const body = card.querySelector(".citation-card-body");
        const header = card.querySelector(".citation-card-header");
        if (body && !body.hidden) return;
        if (body) body.hidden = false;
        if (header) header.setAttribute("aria-expanded", "true");
        card.querySelector(".citation-chevron").textContent = "▾";
      });
    });
    actions.appendChild(expandBtn);

    evidencePanel.appendChild(citationList);
    evidencePanel.appendChild(actions);
    answerPanel.appendChild(evidencePanel);
    bubble.appendChild(answerPanel);
  } else {
    contentDiv.textContent = content;
    bubble.appendChild(contentDiv);
  }

  row.appendChild(bubble);
  els.chat.appendChild(row);
  els.chat.scrollTop = els.chat.scrollHeight;
}

function setLoading(loading) {
  state.loading = loading;
  els.sendBtn.disabled = loading || !els.question.value.trim();
  const existing = document.getElementById("loadingBubble");
  if (loading) {
    if (existing) return;
    const row = document.createElement("div");
    row.className = "msg-row assistant";
    row.id = "loadingBubble";
    const bubble = document.createElement("div");
    bubble.className = "bubble";
    bubble.style.opacity = "0.7";
    bubble.textContent = `AI đang quét tài liệu [${state.selectedDocName}]...`;
    row.appendChild(bubble);
    els.chat.appendChild(row);
    els.chat.scrollTop = els.chat.scrollHeight;
  } else if (existing) {
    existing.remove();
  }
}

els.question.addEventListener("input", () => {
  els.sendBtn.disabled = state.loading || !els.question.value.trim();
});

els.chatForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const question = els.question.value.trim();
  if (!question) return;

  els.question.value = "";
  els.sendBtn.disabled = true;
  addMessage("user", question);
  setLoading(true);

  try {
    const res = await queryWorkspace(question);
    setLoading(false);
    addMessage("assistant", res.answer, res.sources, res.grounded, res.citation_issues || []);
  } catch (err) {
    setLoading(false);
    addMessage("assistant", "Đã xảy ra lỗi khi kết nối tới AI RAG Engine.");
  }
});

// Khởi chạy ban đầu
renderDocMenu();