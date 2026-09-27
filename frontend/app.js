const API_BASE_URL = "http://localhost:8001/api";

const ASPICE_PROCESSES = [
  { id: "MAN.3", name: "Project Management" },
  { id: "SYS.2", name: "System Requirements Analysis" },
  { id: "SYS.3", name: "System Architectural Design" },
  { id: "SWE.1", name: "Software Requirements Analysis" },
  { id: "SWE.2", name: "Software Architectural Design" },
  { id: "SWE.3", name: "Software Detailed Design" },
  { id: "SWE.4", name: "Software Unit Verification" },
];

const state = {
  workspaceId: "project_alpha",
  selectedProcess: "SYS.2",
  file: null,
  loading: false,
};

const els = {
  workspaceId: document.getElementById("workspaceId"),
  processButtons: document.getElementById("processButtons"),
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

function renderProcessButtons() {
  els.processButtons.innerHTML = "";
  for (const proc of ASPICE_PROCESSES) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "process-btn" + (proc.id === state.selectedProcess ? " active" : "");
    btn.textContent = `${proc.id}: ${proc.name}`;
    btn.addEventListener("click", () => {
      state.selectedProcess = proc.id;
      els.uploadTargetProcess.textContent = proc.id;
      els.headerProcess.textContent = proc.id;
      renderProcessButtons();
    });
    els.processButtons.appendChild(btn);
  }
}

els.workspaceId.addEventListener("input", (e) => {
  state.workspaceId = e.target.value;
  els.headerWorkspace.textContent = state.workspaceId;
});

els.fileInput.addEventListener("change", (e) => {
  state.file = e.target.files?.[0] || null;
  els.uploadBtn.style.display = state.file ? "flex" : "none";
});

async function uploadDocument(workspaceId, processId, file) {
  const formData = new FormData();
  formData.append("workspace_id", workspaceId);
  formData.append("process_id", processId);
  formData.append("file", file);

  const res = await fetch(`${API_BASE_URL}/upload`, {
    method: "POST",
    body: formData,
  });

  if (!res.ok) {
    const detail = await res.json().catch(() => null);
    throw new Error(detail?.detail || "Lỗi khi tải lên tài liệu");
  }
  return res.json();
}

async function queryWorkspace(workspaceId, question) {
  const payload = {
    workspace_id: workspaceId,
    question,
    process_id: state.selectedProcess,
    mode: "general",
    k: 5,
  };

  const res = await fetch(`${API_BASE_URL}/query`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    const detail = await res.json().catch(() => null);
    throw new Error(detail?.detail || "Lỗi khi truy vấn AI");
  }
  return res.json();
}

els.uploadForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.file) return;
  els.uploadStatus.textContent = "Đang tải lên và embedding văn bản...";
  try {
    const res = await uploadDocument(state.workspaceId, state.selectedProcess, state.file);
    // [ĐÃ SỬA] Đổi sang chunk_count và original_filename
    els.uploadStatus.textContent = `Thành công! Đã lưu ${res.chunk_count} chunks từ file ${res.original_filename}`;
    state.file = null;
    els.fileInput.value = "";
    els.uploadBtn.style.display = "none";
  } catch (err) {
    els.uploadStatus.textContent = err.message || "Lỗi tải lên tài liệu.";
  }
});

function addMessage(role, content, sources) {
  els.emptyState.style.display = "none";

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
      // [ĐÃ SỬA] Hiển thị đúng label, tên file và mục heading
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
    bubble.textContent = "Loading...";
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
    const res = await queryWorkspace(state.workspaceId, question);
    setLoading(false);
    addMessage("assistant", res.answer, res.sources);
  } catch (err) {
    setLoading(false);
    addMessage("assistant", "Đã xảy ra lỗi khi kết nối tới AI RAG Engine.");
  }
});

renderProcessButtons();