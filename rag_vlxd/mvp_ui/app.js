const chatMessages = document.getElementById("chatMessages");
const chatForm = document.getElementById("chatForm");
const questionInput = document.getElementById("questionInput");
const apiBaseUrlInput = document.getElementById("apiBaseUrl");
const topKInput = document.getElementById("topKInput");
const sendBtn = document.getElementById("sendBtn");

const stageNodes = {
  input: document.getElementById("stage-input"),
  directLlm: document.getElementById("stage-direct-llm"),
  encoder: document.getElementById("stage-encoder"),
  vector: document.getElementById("stage-vector"),
  context: document.getElementById("stage-context"),
  finalLlm: document.getElementById("stage-final-llm"),
};

function appendMessage(role, text) {
  const el = document.createElement("div");
  el.className = `msg ${role}`;
  el.textContent = text;
  chatMessages.appendChild(el);
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

function setStage(stageKey, text, status = "pending") {
  const node = stageNodes[stageKey];
  if (!node) return;
  node.classList.remove("stage-pending", "stage-success");
  node.classList.add(status === "success" ? "stage-success" : "stage-pending");
  const content = node.querySelector(".trace-content");
  if (content) content.textContent = text;
}

function setLoadingStages(question) {
  setStage(
    "input",
    `User input received:\n${question}\n\nStatus: text normalized and ready for dual-path processing.`,
    "success",
  );
  setStage("directLlm", "Passing original question to direct LLM path...", "pending");
  setStage("encoder", "Encoding question into semantic vector...", "pending");
  setStage("vector", "Querying Vector Database for top-k relevant chunks...", "pending");
  setStage("context", "Building grounded context from retrieved chunks...", "pending");
  setStage("finalLlm", "Composing final prompt and generating answer...", "pending");
}

function toPrettyJson(obj) {
  return JSON.stringify(obj, null, 2);
}

function renderTrace(data) {
  const trace = data.trace || {};
  const citations = Array.isArray(data.citations) ? data.citations : [];

  setStage(
    "directLlm",
    `Model: ${trace.directLlmPath?.model || "N/A"}\n` +
      `Behavior: original question preserved\n` +
      `Note: ${trace.directLlmPath?.note || ""}`,
    "success",
  );

  setStage(
    "encoder",
    `Model: ${trace.encoder?.model || "N/A"}\n` +
      `Question length: ${trace.input?.questionLength ?? "N/A"} chars\n` +
      `Vector dims: ${trace.encoder?.vectorDimensions ?? "N/A"}\n` +
      `Note: ${trace.encoder?.note || ""}`,
    "success",
  );

  setStage(
    "vector",
    `Retrieval type: ${trace.vectorDatabase?.retrievalType || "semantic_vector_search"}\n` +
      `Similarity: ${trace.vectorDatabase?.similarityMetric || "cosine"}\n` +
      `Index: ${trace.vectorDatabase?.indexName || "rag-vlxd-index"}\n` +
      `Sort mode: ${trace.vectorDatabase?.sortMode || data.sortMode || "relevance"}\n` +
      `Sort field: ${trace.vectorDatabase?.sortField || "N/A"}\n` +
      `TopK (final): ${trace.vectorDatabase?.topK ?? data.topK ?? "N/A"}\n` +
      `Semantic candidates: ${trace.vectorDatabase?.semanticCandidates ?? citations.length}\n` +
      `Selected results: ${trace.vectorDatabase?.selectedCount ?? citations.length}\n` +
      `Filters: ${toPrettyJson(trace.vectorDatabase?.filters || {})}\n\n` +
      `Query vector preview (first 8 dims):\n${toPrettyJson(
        trace.vectorDatabase?.queryVectorPreview || [],
      )}\n\n` +
      `Record schema:\n${toPrettyJson(trace.vectorDatabase?.recordSchema || {})}\n\n` +
      `Embedding source:\n${toPrettyJson(trace.vectorDatabase?.embeddingSource || {})}\n\n` +
      `Top citations preview:\n${toPrettyJson(
        citations.slice(0, 3).map((c) => ({
          id: c.id,
          score: c.score,
          ten_vat_lieu: c.metadata?.ten_vat_lieu,
          nha_cung_cap: c.metadata?.nha_cung_cap,
          source_file: c.metadata?.source_file,
        })),
      )}`,
    "success",
  );

  setStage(
    "context",
    `Context length: ${trace.contextBuilder?.contextLength ?? "N/A"} chars\n` +
      `Preview:\n${trace.contextBuilder?.preview || "(no context preview)"}`,
    "success",
  );

  setStage(
    "finalLlm",
    `Model: ${trace.generation?.model || "N/A"}\n\n` +
      `System prompt preview:\n${trace.generation?.systemPromptPreview || ""}\n\n` +
      `User prompt preview:\n${trace.generation?.userPromptPreview || ""}`,
    "success",
  );
}

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = questionInput.value.trim();
  if (!question) return;

  const baseUrl = apiBaseUrlInput.value.trim().replace(/\/+$/, "");
  const topK = Number(topKInput.value || 5);

  appendMessage("user", question);
  appendMessage("meta", "Đang xử lý...");
  setLoadingStages(question);
  sendBtn.disabled = true;

  try {
    const response = await fetch(`${baseUrl}/query`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, topK, debug: true }),
    });

    if (!response.ok) {
      const errText = await response.text();
      throw new Error(`HTTP ${response.status}: ${errText}`);
    }

    const data = await response.json();
    const answer = data.answer || "(empty answer)";
    appendMessage("assistant", answer);
    appendMessage(
      "meta",
      `Citations: ${Array.isArray(data.citations) ? data.citations.length : 0} | topK=${data.topK}`,
    );
    renderTrace(data);
  } catch (error) {
    appendMessage("assistant", `Loi truy van: ${error.message}`);
    setStage("finalLlm", `Error:\n${error.message}`, "pending");
  } finally {
    sendBtn.disabled = false;
    questionInput.value = "";
    questionInput.focus();
  }
});
