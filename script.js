const dropzone = document.getElementById("dropzone");
const fileInput = document.getElementById("fileInput");
const browseLink = document.getElementById("browseLink");
const uploadStatus = document.getElementById("uploadStatus");
const sourceList = document.getElementById("sourceList");
const clearBtn = document.getElementById("clearBtn");
const chatForm = document.getElementById("chatForm");
const questionInput = document.getElementById("questionInput");
const messages = document.getElementById("messages");

// ---- Upload handling ----
browseLink.addEventListener("click", () => fileInput.click());
dropzone.addEventListener("click", () => fileInput.click());

dropzone.addEventListener("dragover", (e) => {
  e.preventDefault();
  dropzone.classList.add("dragover");
});
dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
dropzone.addEventListener("drop", (e) => {
  e.preventDefault();
  dropzone.classList.remove("dragover");
  if (e.dataTransfer.files.length) uploadFile(e.dataTransfer.files[0]);
});

fileInput.addEventListener("change", () => {
  if (fileInput.files.length) uploadFile(fileInput.files[0]);
});

async function uploadFile(file) {
  const formData = new FormData();
  formData.append("file", file);

  setStatus(`Indexing ${file.name}...`, "");
  try {
    const res = await fetch("/api/upload", { method: "POST", body: formData });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Upload failed");
    setStatus(data.message, "success");
    renderSources(data.sources);
  } catch (err) {
    setStatus(err.message, "error");
  }
  fileInput.value = "";
}

function setStatus(text, cls) {
  uploadStatus.textContent = text;
  uploadStatus.className = "status" + (cls ? " " + cls : "");
}

function renderSources(sources) {
  sourceList.innerHTML = "";
  if (!sources.length) {
    sourceList.innerHTML = `<li class="empty">No documents yet</li>`;
    return;
  }
  sources.forEach((s) => {
    const li = document.createElement("li");
    li.textContent = s;
    sourceList.appendChild(li);
  });
}

// ---- Clear ----
clearBtn.addEventListener("click", async () => {
  if (!confirm("Remove all indexed documents?")) return;
  const res = await fetch("/api/clear", { method: "POST" });
  const data = await res.json();
  renderSources(data.sources);
  setStatus("Store cleared", "success");
});

// ---- Chat ----
chatForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const question = questionInput.value.trim();
  if (!question) return;

  addMessage(question, "user");
  questionInput.value = "";
  const loadingEl = addMessage("Thinking...", "bot loading");

  try {
    const res = await fetch("/api/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    const data = await res.json();
    loadingEl.remove();
    if (!res.ok) {
      addMessage(`⚠️ ${data.error}`, "bot");
      return;
    }
    const el = addMessage(data.answer, "bot");
    if (data.sources && data.sources.length) {
      const src = document.createElement("div");
      src.className = "sources";
      src.textContent = "Sources: " + data.sources.map(s => `${s.source} (${s.score})`).join(", ");
      el.appendChild(src);
    }
  } catch (err) {
    loadingEl.remove();
    addMessage("⚠️ Failed to reach server.", "bot");
  }
});

function addMessage(text, cls) {
  const el = document.createElement("div");
  el.className = "msg " + cls;
  el.textContent = text;
  messages.appendChild(el);
  messages.scrollTop = messages.scrollHeight;
  return el;
}
