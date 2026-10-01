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
  btn.addEventListener("click", () => {
    els.tabBtns.forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const tab = btn.dataset.tab;
    els.chatView.style.display = tab === "chat" ? "flex" : "none";
    els.reviewView.style.display = tab === "review" ? "flex" : "none";
    if (tab === "review") fetchAndRenderReviews();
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

function addMessage(role, content, sources) {
  if (els.emptyState) els.emptyState.style.display = "none";

  const row = document.createElement("div");
  row.className = `msg-row ${role}`;
  const bubble = document.createElement("div");
  bubble.className = "bubble";

  const contentDiv = document.createElement("div");
  contentDiv.textContent = content;
  bubble.appendChild(contentDiv);

  if (sources && sources.length > 0) {
    const sourcesDiv = document.createElement("div");
    sourcesDiv.className = "sources";
    const title = document.createElement("span");
    title.className = "src-title";
    title.textContent = "📚 Nguồn tham khảo (ASPICE Traceability):";
    sourcesDiv.appendChild(title);

    for (const src of sources) {
      const item = document.createElement("div");
      item.className = "src-item";
      const heading = src.heading_path ? ` - ${src.heading_path}` : "";
      item.textContent = `[${src.label}] ${src.source_filename}${heading}`;
      sourcesDiv.appendChild(item);
    }
    bubble.appendChild(sourcesDiv);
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
    addMessage("assistant", res.answer, res.sources);
  } catch (err) {
    setLoading(false);
    addMessage("assistant", "Đã xảy ra lỗi khi kết nối tới AI RAG Engine.");
  }
});

// Khởi chạy ban đầu
renderDocMenu();
fetchAndRenderReviews();