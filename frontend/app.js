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