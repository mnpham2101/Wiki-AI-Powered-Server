const API_BASE_URL = "http://localhost:8001/api";

const state = {
  workspaceId: "project_alpha_v2",
  selectedProcess: "SYS.2",
  selectedDocId: "",        // Rỗng là tìm tất cả, có ID là tìm đích danh 1 file
  selectedDocName: "Tất cả tài liệu",
  file: null,
  loading: false,
  chatSessionId: "",
  turns: [],                // Q&A of the open session, sent on close (TASK-506)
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
  newChatBtn: document.getElementById("newChatBtn"),
  tabBtns: document.querySelectorAll(".tab-btn"),
  chatView: document.getElementById("chatView"),
  reviewView: document.getElementById("reviewView"),
  pendingBadge: document.getElementById("pendingBadge"),
  reviewWsLabel: document.getElementById("reviewWsLabel"),
  reviewListContainer: document.getElementById("reviewListContainer"),
  reviewDetailContainer: document.getElementById("reviewDetailContainer"),
};

const reviewState = {
  reviews: [],
  selectedId: null,
};

// Document/chunk content is untrusted (parsed from uploaded files, which can
// legitimately contain "<...>"-shaped text, e.g. AUTOSAR signal names like
// <CAN_ID>) - never interpolate it into innerHTML/attributes unescaped.
function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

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
  // Only approved files are actually embedded/queryable; pending/rejected
  // ones belong in the "Duyệt tài liệu" tab, not the chat source list.
  const processFiles = allFiles.filter(f =>
    (!f.process_id || f.process_id === state.selectedProcess) && f.status === "approved"
  );

  if (processFiles.length === 0) {
    els.uploadStatus.textContent = `📦 Chưa có tài liệu nào được embed cho ${state.selectedProcess}.`; 
  } else {
    els.uploadStatus.textContent = `✅ ${processFiles.length} tài liệu đã sẵn sàng cho ${state.selectedProcess}.`;
  }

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
    const safeName = escapeHtml(file.original_filename);
    item.innerHTML = `📄 <span title="${safeName}">${safeName}</span>`;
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
  if (els.reviewWsLabel) els.reviewWsLabel.textContent = state.workspaceId;
  renderDocMenu();
  fetchAndRenderReviews();
});

// ---- Tab switching -------------------------------------------------------
els.tabBtns.forEach((btn) => {
  btn.addEventListener("click", async () => {
    els.tabBtns.forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const tab = btn.dataset.tab;
    els.chatView.style.display = tab === "chat" ? "flex" : "none";
    els.reviewView.style.display = tab === "review" ? "flex" : "none";
    if (tab === "chat") {
      await renderDocMenu();
    } else if (tab === "review") {
      await fetchAndRenderReviews();
    }
  });
});

// ---- Document review tab --------------------------------------------------
async function fetchAndRenderReviews() {
  if (els.reviewWsLabel) els.reviewWsLabel.textContent = state.workspaceId;
  try {
    const res = await fetch(`${API_BASE_URL}/document-reviews?workspace_id=${state.workspaceId}`);
    reviewState.reviews = res.ok ? await res.json() : [];
  } catch (err) {
    console.error("Lỗi khi tải danh sách document review:", err);
    reviewState.reviews = [];
  }
  updatePendingBadge();
  renderReviewList();
  if (reviewState.selectedId) {
    const stillThere = reviewState.reviews.find((r) => r.review_id === reviewState.selectedId);
    renderReviewDetail(stillThere || null);
  }
}

function updatePendingBadge() {
  const pending = reviewState.reviews.filter((r) => r.status === "pending_review").length;
  if (!els.pendingBadge) return;
  els.pendingBadge.style.display = pending > 0 ? "inline-block" : "none";
  els.pendingBadge.textContent = String(pending);
}

const STATUS_LABEL = { pending_review: "Chờ duyệt", approved: "Đã duyệt", rejected: "Đã từ chối" };

function renderReviewList() {
  els.reviewListContainer.innerHTML = "";
  if (reviewState.reviews.length === 0) {
    els.reviewListContainer.innerHTML = '<div class="doc-empty">Chưa có tài liệu nào chờ duyệt.</div>';
    return;
  }
  // Chờ duyệt lên đầu danh sách
  const sorted = [...reviewState.reviews].sort((a, b) =>
    (a.status === "pending_review" ? 0 : 1) - (b.status === "pending_review" ? 0 : 1)
  );
  for (const review of sorted) {
    const item = document.createElement("div");
    item.className = `doc-item rv-item ${review.review_id === reviewState.selectedId ? "active" : ""}`;
    const safeName = escapeHtml(review.original_filename);
    item.innerHTML = `📄 <span title="${safeName}">${safeName}</span>
      <span class="rv-status ${review.status}">${STATUS_LABEL[review.status] || review.status}</span>`;
    item.addEventListener("click", () => {
      reviewState.selectedId = review.review_id;
      renderReviewList();
      renderReviewDetail(review);
    });
    els.reviewListContainer.appendChild(item);
  }
}

function renderReviewDetail(review) {
  if (!review) {
    els.reviewDetailContainer.outerHTML = '<div id="reviewDetailContainer" class="rv-empty">Chọn một tài liệu bên trái để xem nội dung đã trích xuất.</div>';
    els.reviewDetailContainer = document.getElementById("reviewDetailContainer");
    return;
  }
  const isPending = review.status === "pending_review";
  const wrap = document.createElement("div");
  wrap.className = "rv-detail";
  wrap.style.height = "100%";

  const warningsHtml = review.warnings.length
    ? `<p style="color:#f59e0b;">⚠️ ${escapeHtml(review.warnings.join(" | "))}</p>` : "";
  wrap.innerHTML = `
    <div class="rv-detail-header">
      <h2>${escapeHtml(review.original_filename)} <span class="rv-status ${review.status}">${STATUS_LABEL[review.status] || review.status}</span></h2>
      <p>Định dạng: ${review.format} · ${review.chunks.length} đoạn trích (${Object.entries(review.counts_by_type).map(([k, v]) => `${k}: ${v}`).join(", ")})</p>
      ${warningsHtml}
    </div>
    <div class="rv-chunks" id="rvChunks"></div>
    <div id="reviewStatusMsg"></div>
    <div class="rv-decision-bar">
      <input type="text" id="reviewerName" placeholder="Tên người duyệt" ${isPending ? "" : "disabled"}>
      <input type="text" id="decisionNote" placeholder="Ghi chú (tuỳ chọn)" ${isPending ? "" : "disabled"}>
      <button type="button" class="rv-approve-btn" id="approveBtn" ${isPending ? "" : "disabled"}>✅ Approve (Duyệt &amp; Embed)</button>
      <button type="button" class="rv-reject-btn" id="rejectBtn" ${isPending ? "" : "disabled"}>❌ Reject (Từ chối)</button>
    </div>
  `;

  const chunksEl = wrap.querySelector("#rvChunks");
  review.chunks.forEach((chunk) => {
    const card = document.createElement("div");
    card.className = "chunk-card";
    const heading = escapeHtml(chunk.heading_path.join(" > ") || "(không có tiêu đề)");
    card.innerHTML = `
      <div class="chunk-card-head">
        <span class="chunk-type-badge">${escapeHtml(chunk.chunk_type)}</span>
        <span>${heading}</span>
      </div>
      <textarea class="chunk-textarea" ${isPending ? "" : "disabled"}>${escapeHtml(chunk.text)}</textarea>
      ${isPending ? `<button type="button" class="chunk-save-btn">💾 Lưu đoạn này</button>` : ""}
    `;
    if (isPending) {
      const textarea = card.querySelector("textarea");
      const saveBtn = card.querySelector(".chunk-save-btn");
      saveBtn.addEventListener("click", () => saveChunkEdit(review.review_id, chunk.index, textarea.value, saveBtn));
    }
    chunksEl.appendChild(card);
  });

  els.reviewDetailContainer.replaceWith(wrap);
  wrap.id = "reviewDetailContainer";
  els.reviewDetailContainer = wrap;

  if (isPending) {
    wrap.querySelector("#approveBtn").addEventListener("click", () => decideReview(review.review_id, "approve"));
    wrap.querySelector("#rejectBtn").addEventListener("click", () => decideReview(review.review_id, "reject"));
  }
}

async function saveChunkEdit(reviewId, index, text, btn) {
  btn.disabled = true;
  btn.textContent = "Đang lưu...";
  try {
    const res = await fetch(`${API_BASE_URL}/document-reviews/${reviewId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ workspace_id: state.workspaceId, edits: [{ index, text }] }),
    });
    if (!res.ok) throw new Error((await res.json().catch(() => null))?.error?.message || "Lỗi khi lưu.");
    btn.textContent = "✅ Đã lưu";
  } catch (err) {
    btn.textContent = "❌ Lỗi";
    console.error(err);
  } finally {
    setTimeout(() => { btn.disabled = false; btn.textContent = "💾 Lưu đoạn này"; }, 1200);
  }
}

async function decideReview(reviewId, action) {
  const reviewer = document.getElementById("reviewerName")?.value.trim();
  const note = document.getElementById("decisionNote")?.value.trim() || "";
  const msgEl = document.getElementById("reviewStatusMsg");
  if (!reviewer) {
    if (msgEl) msgEl.textContent = "⚠️ Cần nhập tên người duyệt trước khi Approve/Reject.";
    return;
  }
  if (msgEl) msgEl.textContent = action === "approve" ? "Đang embedding..." : "Đang xử lý...";
  try {
    const res = await fetch(`${API_BASE_URL}/document-reviews/${reviewId}/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ workspace_id: state.workspaceId, reviewer, note }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data?.error?.message || "Thao tác thất bại.");
    if (msgEl) msgEl.textContent = action === "approve"
      ? "✅ Đã duyệt và embedding thành công. Tài liệu sẵn sàng để hỏi ở tab Chat."
      : "❌ Đã từ chối tài liệu.";
    els.uploadStatus.textContent = action === "approve"
      ? "✅ Tài liệu đã được duyệt và sẵn sàng cho Chat RAG."
      : "⚠️ Tài liệu đã bị từ chối và không được embed vào Chat RAG.";
    await fetchAndRenderReviews();
    await renderDocMenu(); // trạng thái file ở sidebar Chat cũng đổi theo
  } catch (err) {
    if (msgEl) msgEl.textContent = `⚠️ ${err.message}`;
  }
}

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
    } else if (data.status === "pending_review") {
      els.uploadStatus.textContent = `⏳ Đã trích xuất ${data.chunk_count} đoạn từ "${data.original_filename}". Cần duyệt ở tab "Duyệt tài liệu" trước khi embedding.`;
    } else {
      els.uploadStatus.textContent = `✅ Thành công! Đã lưu ${data.chunk_count} chunks từ file ${data.original_filename}`;
    }

    state.file = null;
    els.fileInput.value = "";
    els.uploadBtn.style.display = "none";
    await renderDocMenu(); // Cập nhật lại danh sách file ngay lập tức
    await fetchAndRenderReviews(); // Cập nhật badge "chờ duyệt"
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
    doc_id: state.selectedDocId || null,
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

async function queryWorkspaceStream(question, onChunk, onFinal, onError) {
  const payload = {
    workspace_id: state.workspaceId,
    question,
    process_id: state.selectedProcess,
    doc_id: state.selectedDocId || null,
    mode: "general",
    k: 8,
  };

  try {
    const res = await fetch(`${API_BASE_URL}/query/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!res.ok) {
      const detail = await res.json().catch(() => null);
      throw new Error(detail?.detail || "Lỗi khi truy vấn AI");
    }

    const reader = res.body?.getReader();
    if (!reader) {
      const json = await res.json();
      onFinal(json);
      return;
    }

    const decoder = new TextDecoder();
    let buffer = "";
    let finalPayload = null;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      let boundary;
      while ((boundary = buffer.indexOf("\n\n")) !== -1) {
        const frame = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);

        const lines = frame.split("\n");
        let eventName = "message";
        let data = "";
        for (const line of lines) {
          if (line.startsWith("event:")) {
            eventName = line.slice(6).trim();
          } else if (line.startsWith("data:")) {
            data += line.slice(5).trim();
          }
        }

        if (!data) continue;
        try {
          const payload = JSON.parse(data);
          if (eventName === "delta" && payload.type === "delta") {
            onChunk(payload.text || "");
          } else if (eventName === "final") {
            finalPayload = payload;
            onFinal(payload);
          }
        } catch (err) {
          console.warn("Không parse stream payload:", data, err);
        }
      }
    }

    if (!finalPayload) {
      const fallbackText = buffer.trim();
      if (fallbackText) onChunk(fallbackText);
    }
  } catch (err) {
    onError(err);
  }
}

async function fetchSimilarMemories(question) {
  try {
    const url = new URL(`${API_BASE_URL}/feedback-memory/similar`);
    url.searchParams.set("workspace_id", state.workspaceId);
    url.searchParams.set("question", question);
    url.searchParams.set("limit", "3");
    const res = await fetch(url);
    if (!res.ok) return [];
    const data = await res.json();
    return Array.isArray(data) ? data : [];
  } catch (error) {
    console.warn("Không tải được memory tương tự:", error);
    return [];
  }
}

function addSimilarMemoryBanner(memories) {
  if (!Array.isArray(memories) || memories.length === 0) return;
  const row = document.createElement("div");
  row.className = "msg-row assistant";

  const bubble = document.createElement("div");
  bubble.className = "bubble memory-hint-bubble";

  const header = document.createElement("div");
  header.className = "memory-hint-header";
  header.textContent = "🧠 Memory tương tự";
  bubble.appendChild(header);

  const list = document.createElement("ul");
  list.className = "memory-hint-list";
  memories.slice(0, 3).forEach((memory) => {
    const item = document.createElement("li");
    const summary = memory.comment?.trim() || memory.answer?.trim() || "Không có ghi chú chi tiết.";
    item.innerHTML = `<strong>${escapeHtml(memory.feedback === "not_helpful" ? "Lỗi cũ" : "Feedback cũ")}</strong>: ${escapeHtml(summary)}`;
    list.appendChild(item);
  });
  bubble.appendChild(list);
  row.appendChild(bubble);
  els.chat.appendChild(row);
  els.chat.scrollTop = els.chat.scrollHeight;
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

async function createChatSession() {
  try {
    const response = await fetch(`${API_BASE_URL}/chat-sessions/new`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ workspace_id: state.workspaceId }),
    });
    if (!response.ok) throw new Error("Không tạo được chat session mới.");
    const data = await response.json();
    state.chatSessionId = data.session_id;
    return data;
  } catch (err) {
    console.error(err);
    state.chatSessionId = "anonymous";
    return { session_id: "anonymous" };
  }
}

function resetChat() {
  state.chatSessionId = "";
  els.chat.innerHTML = `
    <div class="empty-state" id="emptyState">
      <h3>Chưa có cuộc hội thoại nào</h3>
      <p>Chọn quy trình ASPICE và tài liệu cụ thể bên trái để bắt đầu tra cứu chính xác 100% với AI.</p>
    </div>
  `;
  createChatSession();
}

// Resolves "save" or "discard"; closing the popup any other way counts as discard,
// so nothing is stored without an explicit yes.
function openSaveContextModal() {
  return new Promise((resolve) => {
    const modal = document.getElementById("saveContextModal");
    const saveBtn = document.getElementById("saveContextSaveBtn");
    const discardBtn = document.getElementById("saveContextDiscardBtn");
    const finish = (value) => {
      modal.classList.remove("open");
      modal.setAttribute("aria-hidden", "true");
      saveBtn.onclick = null;
      discardBtn.onclick = null;
      resolve(value);
    };
    modal.classList.add("open");
    modal.setAttribute("aria-hidden", "false");
    saveBtn.focus();
    saveBtn.onclick = () => finish("save");
    discardBtn.onclick = () => finish("discard");
  });
}

async function postCloseSession(payload) {
  try {
    const response = await fetch(`${API_BASE_URL}/sessions/close`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    return response.ok ? await response.json() : null;
  } catch (err) {
    console.error(err);
    return null;
  }
}

// The one close-session event: ask, send the answer, forget the turns.
async function closeChatSession() {
  if (state.turns.length === 0) return null;
  const payload = {
    workspace_id: state.workspaceId,
    session_id: state.chatSessionId === "anonymous" ? "" : state.chatSessionId,
    consent: (await openSaveContextModal()) === "save",
    turns: state.turns,
  };
  state.turns = [];
  return postCloseSession(payload);
}

function openFeedbackModal() {
  return new Promise((resolve) => {
    const modal = document.getElementById("feedbackModal");
    const input = document.getElementById("feedbackCommentInput");
    const close = (value) => {
      modal.classList.remove("open");
      modal.setAttribute("aria-hidden", "true");
      document.getElementById("feedbackCancelBtn").onclick = null;
      document.getElementById("feedbackSubmitBtn").onclick = null;
      document.getElementById("feedbackCloseBtn").onclick = null;
      input.value = "";
      resolve(value);
    };

    modal.classList.add("open");
    modal.setAttribute("aria-hidden", "false");
    input.focus();
    input.value = "";

    document.getElementById("feedbackCancelBtn").onclick = () => close(null);
    document.getElementById("feedbackCloseBtn").onclick = () => close(null);
    document.getElementById("feedbackSubmitBtn").onclick = () => close(input.value.trim());
    modal.addEventListener("click", (event) => {
      if (event.target === modal) close(null);
    }, { once: true });
  });
}

async function submitFeedback(feedback, question, answer, sources) {
  const payload = {
    workspace_id: state.workspaceId,
    session_id: state.chatSessionId || "anonymous",
    question,
    answer,
    feedback,
    comment: "",
    source_labels: (sources || []).map((s) => s.label),
  };

  const comment = await openFeedbackModal();
  if (comment !== null) payload.comment = comment;

  try {
    const response = await fetch(`${API_BASE_URL}/feedback-memory`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error("Lỗi khi lưu feedback.");
    return await response.json();
  } catch (err) {
    console.error(err);
    return null;
  }
}

function addMessage(role, content, sources, grounded = true, citationIssues = [], meta = {}) {
  if (els.emptyState) els.emptyState.style.display = "none";

  const row = document.createElement("div");
  row.className = `msg-row ${role}`;
  row._meta = meta;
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

    const feedbackRow = document.createElement("div");
    feedbackRow.className = "feedback-row";

    const helpfulBtn = document.createElement("button");
    helpfulBtn.type = "button";
    helpfulBtn.className = "feedback-btn";
    helpfulBtn.textContent = "👍 Hữu ích";
    helpfulBtn.addEventListener("click", async () => {
      helpfulBtn.disabled = true;
      helpfulBtn.classList.add("saved");
      helpfulBtn.textContent = "✅ Đã lưu";
      await submitFeedback("helpful", meta.question || "", meta.answer || content, sources || []);
    });

    const notHelpfulBtn = document.createElement("button");
    notHelpfulBtn.type = "button";
    notHelpfulBtn.className = "feedback-btn";
    notHelpfulBtn.textContent = "👎 Chưa đúng";
    notHelpfulBtn.addEventListener("click", async () => {
      notHelpfulBtn.disabled = true;
      notHelpfulBtn.classList.add("saved");
      notHelpfulBtn.textContent = "✅ Đã lưu";
      await submitFeedback("not_helpful", meta.question || "", meta.answer || content, sources || []);
    });

    feedbackRow.appendChild(helpfulBtn);
    feedbackRow.appendChild(notHelpfulBtn);
    bubble.appendChild(feedbackRow);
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

els.newChatBtn.addEventListener("click", async () => {
  await closeChatSession();
  resetChat();
  await createChatSession();
});

els.chatForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const question = els.question.value.trim();
  if (!question) return;

  els.question.value = "";
  els.sendBtn.disabled = true;
  addMessage("user", question);
  if (!state.chatSessionId) await createChatSession();
  const similarMemories = await fetchSimilarMemories(question);
  if (similarMemories.length > 0) {
    addSimilarMemoryBanner(similarMemories);
  }
  setLoading(true);

  const streamingBubble = document.getElementById("loadingBubble");
  let streamText = "";

  try {
    await queryWorkspaceStream(
      question,
      (chunk) => {
        streamText += chunk;
        if (streamingBubble) {
          const bubble = streamingBubble.querySelector(".bubble");
          if (bubble) bubble.textContent = streamText;
        }
      },
      (finalPayload) => {
        setLoading(false);
        const answer = finalPayload?.answer || streamText || "Không có phản hồi.";
        state.turns.push({
          question,
          answer,
          sources: (finalPayload?.sources || []).map((s) => ({
            source_filename: s.source_filename || "",
            heading_path: s.heading_path || "",
          })),
        });
        addMessage(
          "assistant",
          answer,
          finalPayload?.sources || [],
          Boolean(finalPayload?.grounded),
          finalPayload?.citation_issues || [],
          { question, answer }
        );
      },
      (err) => {
        setLoading(false);
        addMessage("assistant", `Đã xảy ra lỗi khi kết nối tới AI RAG Engine. ${err.message || ""}`.trim());
      }
    );
  } catch (err) {
    setLoading(false);
    addMessage("assistant", "Đã xảy ra lỗi khi kết nối tới AI RAG Engine.");
  }
});

// Browser close: a page cannot show its own popup or wait for an answer while
// unloading, so park the unsaved session locally (nothing is sent) and ask on
// the next load instead.
const PENDING_SESSION_KEY = "pendingSessionContext";

window.addEventListener("beforeunload", () => {
  if (state.turns.length === 0) return;
  try {
    localStorage.setItem(PENDING_SESSION_KEY, JSON.stringify({
      workspace_id: state.workspaceId,
      session_id: state.chatSessionId === "anonymous" ? "" : state.chatSessionId,
      turns: state.turns,
    }));
  } catch (err) {
    console.error(err);
  }
});

async function offerPendingSession() {
  let pending = null;
  try {
    pending = JSON.parse(localStorage.getItem(PENDING_SESSION_KEY) || "null");
  } catch (err) {
    console.error(err);
  }
  if (!pending || !Array.isArray(pending.turns) || pending.turns.length === 0) return;
  pending.consent = (await openSaveContextModal()) === "save";
  await postCloseSession(pending);
  try {
    localStorage.removeItem(PENDING_SESSION_KEY);
  } catch (err) {
    console.error(err);
  }
}

// Khởi chạy ban đầu
offerPendingSession();
createChatSession();
renderDocMenu();
fetchAndRenderReviews();