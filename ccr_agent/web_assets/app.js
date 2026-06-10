const form = document.getElementById("ask-form");
const button = document.getElementById("submit");
const answer = document.getElementById("answer");
const citations = document.getElementById("citations");
const status = document.getElementById("status");
const chunkCount = document.getElementById("chunk-count");
const query = document.getElementById("query");

document.querySelectorAll("[data-query]").forEach((item) => {
  item.addEventListener("click", () => {
    query.value = item.dataset.query;
    query.focus();
  });
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  button.disabled = true;
  status.textContent = "Working...";
  chunkCount.textContent = "Working";
  citations.innerHTML = `<div class="empty-state">Searching.</div>`;

  try {
    const payload = {
      query: query.value,
      top_k: 6,
      title: null,
      llm: 'auto',
      embedding_provider: null,
    };

    const response = await fetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || "Request failed");
    }

    // Remove any 'Source:' lines from the returned answer for frontend privacy
    const cleanedAnswer = String(data.answer).replace(/\n\s*Source:\s*.*(?:\n|$)/g, "\n");
    answer.textContent = cleanedAnswer;
    chunkCount.textContent = `${data.result_count} chunks`;
    status.textContent = "Answer ready.";

    if (!data.citations.length) {
      citations.innerHTML = `<div class="empty-state">No citations.</div>`;
      return;
    }

    citations.innerHTML = data.citations.map((item) => `
      <article class="citation">
        <strong>${escapeHtml(item.citation)}</strong>
        <span>${escapeHtml(item.heading || "Untitled section")}</span>
        ${item.breadcrumb_path ? `<span>${escapeHtml(item.breadcrumb_path)}</span>` : ""}
        <!-- source_url intentionally omitted from frontend -->
      </article>
    `).join("");
  } catch (error) {
    answer.textContent = error.message;
    citations.innerHTML = `<div class="empty-state">No citations.</div>`;
    status.textContent = "Request failed.";
    chunkCount.textContent = "0 chunks";
  } finally {
    button.disabled = false;
  }
});

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;",
  }[char]));
}

function escapeAttr(value) {
  return escapeHtml(value).replace(/`/g, "&#096;");
}
