// NotebookLM home page: notebooks (search/sort/grid-list) + notebook
// detail (sources, upload, pasted text, source guide).
// All server data is inserted with textContent only — never innerHTML —
// so source titles and extracted text cannot inject markup.

let currentNotebook = null;
let viewMode = localStorage.getItem("nb-view") || "list";

const $ = (id) => document.getElementById(id);

// Phase 7 — sharing roles + viewer mode. A request that acts with the
// viewer role identifies itself with the X-Share-Role header; the API
// refuses every write for such requests (403), and the detail view
// hides the edit controls with the "viewer" class (see style.css).
function viewerKey() {
  return currentNotebook ? `nb-viewer-${currentNotebook.id}` : null;
}

function isViewerMode() {
  return !!currentNotebook && localStorage.getItem(viewerKey()) === "1";
}

function applyViewerMode() {
  if (!currentNotebook) return;
  $("detail").classList.toggle("viewer", isViewerMode());
  $("viewer-toggle").textContent = isViewerMode()
    ? "بازگشت به حالت ویرایش"
    : "مشاهده به‌عنوان بیننده";
  if (isViewerMode()) {
    $("share-status").textContent =
      "در حالت بیننده هستی: ویرایش پنهان است و سرور هم نوشتن را رد می‌کند.";
  }
}

const nativeFetch = window.fetch.bind(window);
window.fetch = (input, init = {}) => {
  const url = typeof input === "string" ? input : input.url;
  if (
    currentNotebook &&
    isViewerMode() &&
    url.startsWith(`/api/notebooks/${currentNotebook.id}/`)
  ) {
    const headers = new Headers(init.headers || {});
    headers.set("X-Share-Role", "viewer");
    init = { ...init, headers };
  }
  return nativeFetch(input, init);
};

function showError(el, message) {
  el.textContent = message;
  el.hidden = false;
}

async function apiError(res, fallback) {
  const data = await res.json().catch(() => ({}));
  return new Error(data.detail || fallback);
}

function applyViewMode() {
  const list = $("notebook-list");
  list.classList.toggle("grid", viewMode === "grid");
  $("view-list").setAttribute("aria-pressed", String(viewMode === "list"));
  $("view-grid").setAttribute("aria-pressed", String(viewMode === "grid"));
}

async function loadNotebooks() {
  const list = $("notebook-list");
  const params = new URLSearchParams();
  const q = $("search").value.trim();
  if (q) params.set("q", q);
  params.set("sort", $("sort").value);
  try {
    const res = await fetch(`/api/notebooks?${params}`);
    if (!res.ok) throw await apiError(res, "بارگذاری دفترچه‌ها ممکن نشد.");
    const items = await res.json();
    list.replaceChildren();
    if (!items.length) {
      const li = document.createElement("li");
      li.className = "muted";
      li.textContent = "دفترچه‌ای پیدا نشد.";
      list.appendChild(li);
      return;
    }
    for (const nb of items) {
      const li = document.createElement("li");
      li.className = "notebook-item";
      const openBtn = document.createElement("button");
      openBtn.type = "button";
      openBtn.className = "nb-open";
      const title = document.createElement("strong");
      title.textContent = (nb.pinned ? "📌 " : "") + nb.title;
      openBtn.appendChild(title);
      if (nb.description) {
        const desc = document.createElement("small");
        desc.textContent = nb.description;
        openBtn.appendChild(desc);
      }
      openBtn.addEventListener("click", () => openNotebook(nb.id));
      li.appendChild(openBtn);
      list.appendChild(li);
    }
  } catch (err) {
    list.replaceChildren();
    const li = document.createElement("li");
    li.className = "error";
    li.textContent = err.message;
    list.appendChild(li);
  }
}

async function openNotebook(id) {
  try {
    const res = await fetch(`/api/notebooks/${id}`);
    if (!res.ok) throw await apiError(res, "باز کردن دفترچه ممکن نشد.");
    currentNotebook = await res.json();
    $("detail-title").textContent =
      (currentNotebook.pinned ? "📌 " : "") + currentNotebook.title;
    $("detail-description").textContent = currentNotebook.description || "";
    $("notebook-summary").hidden = true;
    $("guide-panel").hidden = true;
    $("detail").hidden = false;
    $("detail").scrollIntoView({ behavior: "smooth" });
    await loadSources();
    $("chat-answer").hidden = true;
    lastAnswer = null;
    $("chat-copy").hidden = true;
    $("chat-save-note").hidden = true;
    await loadChatHistory();
    await loadCustomization();
    await loadStudio();
    await loadShares();
    await loadNotes();
    applyViewerMode();
  } catch (err) {
    showError($("form-error"), err.message);
  }
}

async function loadSources() {
  const list = $("source-list");
  if (!currentNotebook) return;
  try {
    const res = await fetch(`/api/notebooks/${currentNotebook.id}/sources`);
    if (!res.ok) throw await apiError(res, "بارگذاری منابع ممکن نشد.");
    const items = await res.json();
    list.replaceChildren();
    if (!items.length) {
      const li = document.createElement("li");
      li.className = "muted";
      li.textContent = "هنوز منبعی اضافه نشده است.";
      list.appendChild(li);
      return;
    }
    for (const src of items) {
      const li = document.createElement("li");
      li.className = "source-item";
      li.dataset.sourceId = String(src.id);

      const select = document.createElement("input");
      select.type = "checkbox";
      select.className = "edit-only";
      select.checked = src.selected;
      select.title = "انتخاب برای چت";
      select.addEventListener("change", async () => {
        await patchSource(src.id, { selected: select.checked });
      });

      const body = document.createElement("div");
      body.className = "source-body";
      const title = document.createElement("strong");
      title.textContent = (src.starred ? "⭐ " : "") + src.title;
      body.appendChild(title);
      const meta = document.createElement("small");
      const kindLabels = {
        file: "فایل",
        text: "متن",
        web: "وب",
        youtube: "یوتیوب",
        image: "عکس (OCR)",
        audio: "صوتی",
      };
      const kindLabel = kindLabels[src.kind] || src.kind;
      const words = src.content_text.split(/\s+/).filter(Boolean).length;
      meta.textContent = `${kindLabel} · ${words.toLocaleString("fa-IR")} کلمه` +
        (src.original_name ? ` · ${src.original_name}` : "");
      body.appendChild(meta);
      if (!src.content_text.trim()) {
        const empty = document.createElement("small");
        empty.className = "error";
        empty.textContent = "متنی از این فایل استخراج نشد (ممکن است اسکن‌شده باشد).";
        body.appendChild(empty);
      }

      const actions = document.createElement("div");
      actions.className = "actions";
      const guideBtn = document.createElement("button");
      guideBtn.type = "button";
      guideBtn.className = "btn-secondary";
      guideBtn.textContent = "راهنمای منبع";
      guideBtn.addEventListener("click", () => showGuide(src.id, src.title));
      const starBtn = document.createElement("button");
      starBtn.type = "button";
      starBtn.className = "btn-secondary edit-only";
      starBtn.textContent = src.starred ? "برداشتن نشان" : "نشان‌کردن";
      starBtn.addEventListener("click", async () => {
        await patchSource(src.id, { starred: !src.starred });
      });
      const renameBtn = document.createElement("button");
      renameBtn.type = "button";
      renameBtn.className = "btn-secondary edit-only";
      renameBtn.textContent = "تغییر نام";
      renameBtn.addEventListener("click", async () => {
        const next = prompt("نام تازه منبع:", src.title);
        if (next && next.trim() && next.trim() !== src.title) {
          await patchSource(src.id, { title: next.trim() });
        }
      });
      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "btn-secondary edit-only";
      copyBtn.textContent = "کپی به دفترچه دیگر";
      copyBtn.addEventListener("click", async () => {
        await copySourceToNotebook(src);
      });
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn-danger edit-only";
      delBtn.textContent = "حذف";
      delBtn.addEventListener("click", async () => {
        if (!confirm(`منبع «${src.title}» حذف شود؟`)) return;
        const res = await fetch(
          `/api/notebooks/${currentNotebook.id}/sources/${src.id}`,
          { method: "DELETE" },
        );
        if (!res.ok) {
          showError($("source-error"), "حذف منبع ممکن نشد.");
          return;
        }
        await loadSources();
      });
      actions.append(guideBtn, starBtn, renameBtn, copyBtn, delBtn);

      li.append(select, body, actions);
      list.appendChild(li);
    }
  } catch (err) {
    showError($("source-error"), err.message);
  }
}

async function patchSource(id, patch) {
  const res = await fetch(
    `/api/notebooks/${currentNotebook.id}/sources/${id}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    },
  );
  if (!res.ok) {
    showError($("source-error"), "به‌روزرسانی منبع ممکن نشد.");
    return;
  }
  await loadSources();
}

async function showGuide(id, title) {
  const panel = $("guide-panel");
  try {
    const res = await fetch(
      `/api/notebooks/${currentNotebook.id}/sources/${id}/guide`,
    );
    if (!res.ok) throw await apiError(res, "راهنمای منبع ممکن نشد.");
    const guide = await res.json();
    panel.replaceChildren();
    const heading = document.createElement("h3");
    heading.textContent = `راهنمای منبع: ${title}`;
    panel.appendChild(heading);
    const addSection = (label, lines) => {
      if (!lines.length) return;
      const h = document.createElement("h4");
      h.textContent = label;
      panel.appendChild(h);
      const ul = document.createElement("ul");
      for (const line of lines) {
        const li = document.createElement("li");
        li.textContent = line;
        ul.appendChild(li);
      }
      panel.appendChild(ul);
    };
    if (guide.summary) {
      const h = document.createElement("h4");
      h.textContent = "خلاصه";
      panel.appendChild(h);
      const p = document.createElement("p");
      p.textContent = guide.summary;
      panel.appendChild(p);
    }
    addSection("نکته‌های کلیدی", guide.key_points);
    addSection("کلیدواژه‌ها", guide.keywords);
    addSection("فهرست مطالب", guide.toc);
    const meta = document.createElement("p");
    meta.className = "muted";
    meta.textContent = `${guide.word_count.toLocaleString("fa-IR")} کلمه`;
    panel.appendChild(meta);
    panel.hidden = false;
    panel.scrollIntoView({ behavior: "smooth" });
  } catch (err) {
    showError($("source-error"), err.message);
  }
}

$("create-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const errorEl = $("form-error");
  errorEl.hidden = true;
  const title = $("title").value.trim();
  const description = $("description").value.trim();
  try {
    const res = await fetch("/api/notebooks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, description: description || null }),
    });
    if (!res.ok) throw await apiError(res, "ساختن دفترچه ممکن نشد.");
    $("title").value = "";
    $("description").value = "";
    await loadNotebooks();
  } catch (err) {
    showError(errorEl, err.message);
  }
});

let searchTimer = null;
$("search").addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadNotebooks, 300);
});
$("sort").addEventListener("change", loadNotebooks);
$("view-list").addEventListener("click", () => {
  viewMode = "list";
  localStorage.setItem("nb-view", viewMode);
  applyViewMode();
});
$("view-grid").addEventListener("click", () => {
  viewMode = "grid";
  localStorage.setItem("nb-view", viewMode);
  applyViewMode();
});

$("detail-close").addEventListener("click", () => {
  currentNotebook = null;
  $("detail").hidden = true;
});

$("action-pin").addEventListener("click", async () => {
  if (!currentNotebook) return;
  const res = await fetch(`/api/notebooks/${currentNotebook.id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pinned: !currentNotebook.pinned }),
  });
  if (!res.ok) {
    showError($("source-error"), "سنجاق کردن ممکن نشد.");
    return;
  }
  await openNotebook(currentNotebook.id);
  await loadNotebooks();
});

$("action-rename").addEventListener("click", async () => {
  if (!currentNotebook) return;
  const next = prompt("نام تازه دفترچه:", currentNotebook.title);
  if (!next || !next.trim() || next.trim() === currentNotebook.title) return;
  const res = await fetch(`/api/notebooks/${currentNotebook.id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title: next.trim() }),
  });
  if (!res.ok) {
    showError($("source-error"), "تغییر نام ممکن نشد.");
    return;
  }
  await openNotebook(currentNotebook.id);
  await loadNotebooks();
});

$("action-copy").addEventListener("click", async () => {
  if (!currentNotebook) return;
  const res = await fetch(`/api/notebooks/${currentNotebook.id}/copy`, {
    method: "POST",
  });
  if (!res.ok) {
    showError($("source-error"), "کپی دفترچه ممکن نشد.");
    return;
  }
  await loadNotebooks();
  showError($("source-error"), ""); // clear stale error
  $("source-error").hidden = true;
});

$("action-delete").addEventListener("click", async () => {
  if (!currentNotebook) return;
  if (!confirm(`دفترچه «${currentNotebook.title}» و همه منابع آن حذف شود؟`)) return;
  const res = await fetch(`/api/notebooks/${currentNotebook.id}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    showError($("source-error"), "حذف دفترچه ممکن نشد.");
    return;
  }
  currentNotebook = null;
  $("detail").hidden = true;
  await loadNotebooks();
});

$("action-summary").addEventListener("click", async () => {
  if (!currentNotebook) return;
  const box = $("notebook-summary");
  try {
    const res = await fetch(`/api/notebooks/${currentNotebook.id}/summary`);
    if (!res.ok) throw await apiError(res, "خلاصه دفترچه ممکن نشد.");
    const data = await res.json();
    box.replaceChildren();
    const h = document.createElement("h4");
    h.textContent = "خلاصه دفترچه";
    box.appendChild(h);
    const meta = document.createElement("p");
    meta.className = "muted";
    meta.textContent =
      `${data.source_count.toLocaleString("fa-IR")} منبع (` +
      `${data.selected_source_count.toLocaleString("fa-IR")} انتخاب‌شده) · ` +
      `${data.total_words.toLocaleString("fa-IR")} کلمه`;
    box.appendChild(meta);
    if (data.summary) {
      const p = document.createElement("p");
      p.textContent = data.summary;
      box.appendChild(p);
    } else {
      const p = document.createElement("p");
      p.className = "muted";
      p.textContent = "هنوز منبع انتخاب‌شده‌ای نیست.";
      box.appendChild(p);
    }
    if (data.keywords.length) {
      const kw = document.createElement("p");
      kw.textContent = "کلیدواژه‌ها: " + data.keywords.join("، ");
      box.appendChild(kw);
    }
    box.hidden = false;
  } catch (err) {
    showError($("source-error"), err.message);
  }
});

$("upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const errorEl = $("source-error");
  errorEl.hidden = true;
  const file = $("file-input").files[0];
  if (!file || !currentNotebook) return;
  try {
    const form = new FormData();
    form.append("file", file);
    const res = await fetch(
      `/api/notebooks/${currentNotebook.id}/sources/upload`,
      { method: "POST", body: form },
    );
    if (!res.ok) throw await apiError(res, "آپلود ممکن نشد.");
    $("file-input").value = "";
    await loadSources();
  } catch (err) {
    showError(errorEl, err.message);
  }
});

$("text-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const errorEl = $("source-error");
  errorEl.hidden = true;
  const title = $("text-title").value.trim();
  const text = $("text-body").value.trim();
  try {
    const res = await fetch(
      `/api/notebooks/${currentNotebook.id}/sources/text`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title, text }),
      },
    );
    if (!res.ok) throw await apiError(res, "افزودن متن ممکن نشد.");
    $("text-title").value = "";
    $("text-body").value = "";
    await loadSources();
  } catch (err) {
    showError(errorEl, err.message);
  }
});

$("select-all").addEventListener("click", async () => {
  await selectAll(true);
});
$("select-none").addEventListener("click", async () => {
  await selectAll(false);
});

async function selectAll(selected) {
  if (!currentNotebook) return;
  const res = await fetch(
    `/api/notebooks/${currentNotebook.id}/sources/select-all`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ selected }),
    },
  );
  if (!res.ok) {
    showError($("source-error"), "تغییر انتخاب منابع ممکن نشد.");
    return;
  }
  await loadSources();
}


// Phase 3 — chat with verified citations + notebook personalisation.
// Server data is inserted with textContent only, like the rest of this file.
let lastAnswer = null;

function chatBase() {
  return `/api/notebooks/${currentNotebook.id}/chat`;
}

function highlightSource(sourceId) {
  document.querySelectorAll(".source-item.highlight").forEach((el) => {
    el.classList.remove("highlight");
  });
  const row = document.querySelector(`[data-source-id="${sourceId}"]`);
  if (!row) return;
  row.classList.add("highlight");
  row.scrollIntoView({ behavior: "smooth", block: "center" });
}

function renderAnswer(data) {
  const box = $("chat-answer");
  box.replaceChildren();
  const answer = document.createElement("p");
  answer.textContent = data.answer;
  box.appendChild(answer);
  if (data.citations && data.citations.length) {
    const h = document.createElement("h4");
    h.textContent = "استنادها — برای دیدن منبع، روی هر استناد بزن:";
    box.appendChild(h);
    const ul = document.createElement("ul");
    for (const citation of data.citations) {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "citation-btn";
      btn.textContent = `[${citation.index}] ${citation.source_title}: ${citation.quote}`;
      btn.addEventListener("click", () => highlightSource(citation.source_id));
      li.appendChild(btn);
      ul.appendChild(li);
    }
    box.appendChild(ul);
  }
  box.hidden = false;
  $("chat-copy").hidden = false;
  $("chat-save-note").hidden = !data.found;
  lastAnswer = data;
}

function renderSuggested(questions) {
  const wrap = $("chat-suggested");
  wrap.replaceChildren();
  for (const question of questions || []) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn-secondary";
    btn.textContent = question;
    btn.addEventListener("click", () => {
      $("chat-question").value = question;
      $("chat-form").requestSubmit();
    });
    wrap.appendChild(btn);
  }
}

async function askQuestion(question) {
  const errorEl = $("chat-error");
  errorEl.hidden = true;
  try {
    const res = await fetch(chatBase(), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    if (!res.ok) throw await apiError(res, "پرسیدن سؤال ممکن نشد.");
    const data = await res.json();
    renderAnswer(data);
    renderSuggested(data.suggested_questions);
    await loadChatHistory();
  } catch (err) {
    showError(errorEl, err.message);
  }
}

async function loadChatHistory() {
  const list = $("chat-history");
  if (!currentNotebook) return;
  try {
    const res = await fetch(chatBase());
    if (!res.ok) throw await apiError(res, "بارگذاری تاریخچه چت ممکن نشد.");
    const items = await res.json();
    list.replaceChildren();
    if (!items.length) {
      const li = document.createElement("li");
      li.className = "muted";
      li.textContent = "هنوز گفت‌وگویی نیست.";
      list.appendChild(li);
      return;
    }
    for (const msg of items) {
      const li = document.createElement("li");
      li.className = msg.role === "user" ? "chat-user" : "chat-assistant";
      const head = document.createElement("strong");
      head.textContent = msg.role === "user" ? "تو: " : "دفترچه: ";
      li.appendChild(head);
      const body = document.createElement("span");
      body.textContent = msg.content;
      li.appendChild(body);
      if (msg.citations && msg.citations.length) {
        const cites = document.createElement("small");
        cites.textContent =
          "استنادها: " +
          msg.citations
            .map((c) => `[${c.source_id}] ${c.quote}`)
            .join(" · ");
        li.appendChild(cites);
      }
      list.appendChild(li);
    }
  } catch (err) {
    showError($("chat-error"), err.message);
  }
}

async function loadCustomization() {
  if (!currentNotebook) return;
  try {
    const res = await fetch(`${chatBase()}/customization`);
    if (!res.ok) throw await apiError(res, "بارگذاری شخصی‌سازی ممکن نشد.");
    const data = await res.json();
    $("custom-instruction").value = data.custom_instruction || "";
    $("custom-status").textContent = data.custom_instruction
      ? "دستور سفارشی فعال است و لحن چت را عوض می‌کند."
      : "";
  } catch (err) {
    showError($("chat-error"), err.message);
  }
}

$("chat-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentNotebook) return;
  const question = $("chat-question").value.trim();
  if (!question) return;
  $("chat-question").value = "";
  await askQuestion(question);
});

$("chat-copy").addEventListener("click", async () => {
  if (!lastAnswer) return;
  try {
    await navigator.clipboard.writeText(lastAnswer.answer);
    $("chat-error").hidden = true;
    $("custom-status").textContent = "جواب کپی شد.";
  } catch (err) {
    showError($("chat-error"), "کپی کردن ممکن نشد.");
  }
});

$("chat-save-note").addEventListener("click", async () => {
  if (!lastAnswer) return;
  try {
    const res = await fetch(`${chatBase()}/${lastAnswer.message_id}/save-note`, {
      method: "POST",
    });
    if (!res.ok) throw await apiError(res, "ذخیره به‌عنوان یادداشت ممکن نشد.");
    $("custom-status").textContent = "جواب به‌عنوان یادداشت ذخیره شد.";
  } catch (err) {
    showError($("chat-error"), err.message);
  }
});

$("chat-clear").addEventListener("click", async () => {
  if (!currentNotebook) return;
  if (!confirm("همه تاریخچه چت این دفترچه پاک شود؟")) return;
  const res = await fetch(chatBase(), { method: "DELETE" });
  if (!res.ok) {
    showError($("chat-error"), "پاک‌کردن تاریخچه ممکن نشد.");
    return;
  }
  $("chat-answer").hidden = true;
  lastAnswer = null;
  await loadChatHistory();
});

$("custom-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentNotebook) return;
  const instruction = $("custom-instruction").value.trim();
  try {
    const res = await fetch(`${chatBase()}/customization`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ custom_instruction: instruction || null }),
    });
    if (!res.ok) throw await apiError(res, "ذخیره دستور سفارشی ممکن نشد.");
    $("custom-status").textContent = instruction
      ? "دستور سفارشی ذخیره شد و لحن چت را عوض می‌کند."
      : "دستور سفارشی پاک شد.";
  } catch (err) {
    showError($("chat-error"), err.message);
  }
});


// Phase 4 — web/YouTube/image/audio sources + web discovery.
// Server data is inserted with textContent only, like the rest of this file.

function sourcesBase() {
  return `/api/notebooks/${currentNotebook.id}/sources`;
}

async function addUrlSource(kind, url, errorFallback) {
  const errorEl = $("source-error");
  errorEl.hidden = true;
  try {
    const res = await fetch(`${sourcesBase()}/${kind}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    if (!res.ok) throw await apiError(res, errorFallback);
    await loadSources();
  } catch (err) {
    showError(errorEl, err.message);
  }
}

$("web-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentNotebook) return;
  const url = $("web-url").value.trim();
  if (!url) return;
  await addUrlSource("web", url, "افزودن صفحه وب ممکن نشد.");
  $("web-url").value = "";
});

$("youtube-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentNotebook) return;
  const url = $("youtube-url").value.trim();
  if (!url) return;
  await addUrlSource("youtube", url, "افزودن ویدیوی یوتیوب ممکن نشد.");
  $("youtube-url").value = "";
});

$("image-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const errorEl = $("source-error");
  errorEl.hidden = true;
  const file = $("image-input").files[0];
  if (!file || !currentNotebook) return;
  try {
    const form = new FormData();
    form.append("file", file);
    const res = await fetch(`${sourcesBase()}/image`, {
      method: "POST",
      body: form,
    });
    if (!res.ok) throw await apiError(res, "خواندن عکس ممکن نشد.");
    $("image-input").value = "";
    await loadSources();
  } catch (err) {
    showError(errorEl, err.message);
  }
});

$("audio-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const errorEl = $("source-error");
  errorEl.hidden = true;
  const file = $("audio-input").files[0];
  const transcript = $("audio-transcript").value.trim();
  if (!file || !currentNotebook || !transcript) return;
  try {
    const form = new FormData();
    form.append("file", file);
    form.append("transcript", transcript);
    const res = await fetch(`${sourcesBase()}/audio`, {
      method: "POST",
      body: form,
    });
    if (!res.ok) throw await apiError(res, "افزودن صوت ممکن نشد.");
    $("audio-input").value = "";
    $("audio-transcript").value = "";
    await loadSources();
  } catch (err) {
    showError(errorEl, err.message);
  }
});

$("discover-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const errorEl = $("source-error");
  errorEl.hidden = true;
  if (!currentNotebook) return;
  const query = $("discover-query").value.trim();
  const depth = $("discover-depth").value;
  if (!query) return;
  const list = $("discover-list");
  try {
    const res = await fetch(`${sourcesBase()}/discover`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, depth }),
    });
    if (!res.ok) throw await apiError(res, "جستجو در وب ممکن نشد.");
    const items = await res.json();
    list.replaceChildren();
    if (!items.length) {
      const li = document.createElement("li");
      li.className = "muted";
      li.textContent = "نتیجه‌ای پیدا نشد.";
      list.appendChild(li);
      return;
    }
    for (const item of items) {
      const li = document.createElement("li");
      li.className = "source-item";
      const body = document.createElement("div");
      body.className = "source-body";
      const title = document.createElement("strong");
      title.textContent = item.title;
      body.appendChild(title);
      const meta = document.createElement("small");
      meta.textContent = item.url + (item.snippet ? ` — ${item.snippet}` : "");
      body.appendChild(meta);
      const addBtn = document.createElement("button");
      addBtn.type = "button";
      addBtn.className = "btn-secondary";
      addBtn.textContent = "افزودن به‌عنوان منبع";
      addBtn.addEventListener("click", async () => {
        await addUrlSource("web", item.url, "افزودن صفحه وب ممکن نشد.");
      });
      li.append(body, addBtn);
      list.appendChild(li);
    }
  } catch (err) {
    showError(errorEl, err.message);
  }
});

// Phase 5 — Studio: nine basic outputs from the selected sources.
// Phase 6 adds five advanced outputs (data table, slide deck, report,
// infographic, video review). Server data is inserted with textContent
// only, like the rest of this file.
// Audio review is a dialogue script played with the browser's
// SpeechSynthesis — no audio file is created. Video review is slides +
// narration text only — no real video is rendered and no video file
// is created.

function studioBase() {
  return `/api/notebooks/${currentNotebook.id}/studio`;
}

const studioState = new Map(); // output id -> {cardIndex, flipped, answers}

function studioKindLabel(kind) {
  const labels = {
    summary: "خلاصه",
    study_guide: "راهنمای مطالعه",
    flashcards: "فلش‌کارت",
    quiz: "آزمون چهارگزینه‌ای",
    audio_review: "مرور صوتی",
    mind_map: "نقشه ذهنی",
    timeline: "خط زمانی",
    faq: "پرسش‌های پرتکرار",
    briefing_doc: "سند توجیهی",
    data_table: "جدول داده‌ها",
    slide_deck: "ارائه اسلایدی",
    report: "گزارش",
    infographic: "اینفوگرافیک",
    video_review: "مرور ویدیویی",
  };
  return labels[kind] || kind;
}

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function addList(parent, items) {
  if (!items || !items.length) return;
  const ul = el("ul");
  for (const item of items) ul.appendChild(el("li", item));
  parent.appendChild(ul);
}

function addSection(parent, label, items) {
  if (!items || !items.length) return;
  parent.appendChild(el("h4", label));
  addList(parent, items);
}

async function loadStudio() {
  const list = $("studio-list");
  if (!currentNotebook) return;
  try {
    const res = await fetch(studioBase());
    if (!res.ok) throw await apiError(res, "بارگذاری خروجی‌های استودیو ممکن نشد.");
    const items = await res.json();
    list.replaceChildren();
    if (!items.length) {
      list.appendChild(el("li", "هنوز خروجی‌ای ساخته نشده است.", "muted"));
      return;
    }
    for (const out of items) list.appendChild(renderStudioOutput(out));
  } catch (err) {
    showError($("studio-error"), err.message);
  }
}

function renderStudioOutput(out) {
  const li = el("li", null, "studio-item");
  const head = el("div", null, "toolbar");
  head.appendChild(el("h4", `${studioKindLabel(out.kind)} — ${out.title}`));
  const delBtn = el("button", "حذف", "btn-danger edit-only");
  delBtn.type = "button";
  delBtn.addEventListener("click", async () => {
    if (!confirm(`خروجی «${out.title}» حذف شود؟`)) return;
    const res = await fetch(`${studioBase()}/${out.id}`, { method: "DELETE" });
    if (!res.ok) {
      showError($("studio-error"), "حذف خروجی ممکن نشد.");
      return;
    }
    studioState.delete(out.id);
    await loadStudio();
  });
  head.appendChild(delBtn);
  li.appendChild(head);
  if (out.custom_instruction) {
    li.appendChild(el("p", `دستور دلخواه: ${out.custom_instruction}`, "muted"));
  }
  renderStudioContent(li, out);
  li.appendChild(renderFeedback(out));
  return li;
}

function renderStudioContent(li, out) {
  const body = el("div", null, "studio-body");
  const c = out.content || {};
  if (out.kind === "summary") {
    addList(body, c.sentences);
  } else if (out.kind === "study_guide") {
    addSection(body, "فهرست مطالب", c.outline);
    addSection(body, "نکته‌های کلیدی", c.key_points);
    addSection(body, "سؤال‌های پیشنهادی", c.questions);
  } else if (out.kind === "flashcards") {
    renderFlashcards(body, out);
  } else if (out.kind === "quiz") {
    renderQuiz(body, out);
  } else if (out.kind === "audio_review") {
    renderAudioReview(body, out);
  } else if (out.kind === "mind_map") {
    body.appendChild(el("p", c.root));
    const ul = el("ul");
    for (const child of c.children || []) {
      const item = el("li", child.label);
      if (child.notes && child.notes.length) {
        const notes = el("ul");
        for (const note of child.notes) notes.appendChild(el("li", note));
        item.appendChild(notes);
      }
      ul.appendChild(item);
    }
    body.appendChild(ul);
  } else if (out.kind === "timeline") {
    if (c.note) body.appendChild(el("p", c.note, "muted"));
    const ol = el("ol");
    for (const event of c.events || []) {
      ol.appendChild(el("li", event.date ? `${event.date} — ${event.event}` : event.event));
    }
    body.appendChild(ol);
  } else if (out.kind === "faq") {
    for (const pair of c.pairs || []) {
      const details = el("details");
      details.appendChild(el("summary", pair.question));
      details.appendChild(el("p", pair.answer));
      body.appendChild(details);
    }
  } else if (out.kind === "briefing_doc") {
    body.appendChild(el("p", c.purpose));
    addSection(body, "یافته‌های کلیدی", c.key_findings);
    addSection(body, "سؤال‌های باز", c.open_questions);
    addSection(body, "قدم‌های بعد", c.next_steps);
  } else if (out.kind === "data_table") {
    renderDataTable(body, out);
  } else if (out.kind === "slide_deck") {
    renderSlideDeck(body, out);
  } else if (out.kind === "report") {
    renderReport(body, out);
  } else if (out.kind === "infographic") {
    renderInfographic(body, out);
  } else if (out.kind === "video_review") {
    renderVideoReview(body, out);
  }
  li.appendChild(body);
}

function renderFeedback(out) {
  const row = el("div", null, "actions");
  row.appendChild(el("span", "این خروجی مفید بود؟", "muted"));
  for (const [value, label] of [["up", "👍"], ["down", "👎"]]) {
    const btn = el("button", label, "btn-secondary edit-only");
    btn.type = "button";
    btn.setAttribute("aria-pressed", String(out.feedback === value));
    btn.addEventListener("click", async () => {
      const res = await fetch(`${studioBase()}/${out.id}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ feedback: value }),
      });
      if (!res.ok) {
        showError($("studio-error"), "ثبت بازخورد ممکن نشد.");
        return;
      }
      await loadStudio();
    });
    row.appendChild(btn);
  }
  return row;
}

function flashcardState(out) {
  if (!studioState.has(out.id)) {
    studioState.set(out.id, { cardIndex: 0, flipped: false });
  }
  return studioState.get(out.id);
}

function renderFlashcards(body, out) {
  const cards = out.content.cards || [];
  if (!cards.length) {
    body.appendChild(el("p", "کارتی ساخته نشد.", "muted"));
    return;
  }
  const state = flashcardState(out);
  const knownCount = cards.filter((card) => card.known).length;
  const percent = cards.length ? Math.round((100 * knownCount) / cards.length) : 0;

  const progress = el("div", null, "progress");
  const bar = el("div", null, "progress-bar");
  bar.style.width = `${percent}%`;
  progress.appendChild(bar);
  body.appendChild(progress);
  body.appendChild(
    el("p", `${knownCount.toLocaleString("fa-IR")} از ${cards.length.toLocaleString("fa-IR")} کارت — ${percent.toLocaleString("fa-IR")}٪ بلدم`, "muted"),
  );

  const card = cards[state.cardIndex];
  const cardBox = el("button", null, "flashcard");
  cardBox.type = "button";
  cardBox.textContent = state.flipped ? card.answer : card.question;
  cardBox.addEventListener("click", () => {
    state.flipped = !state.flipped;
    loadStudio();
  });
  body.appendChild(cardBox);
  body.appendChild(
    el("p", `کارت ${state.cardIndex + 1} از ${cards.length} — برای دیدن جواب، روی کارت بزن.`, "muted"),
  );

  const nav = el("div", null, "actions");
  const prevBtn = el("button", "قبلی", "btn-secondary");
  prevBtn.type = "button";
  prevBtn.disabled = state.cardIndex === 0;
  prevBtn.addEventListener("click", () => {
    state.cardIndex = Math.max(0, state.cardIndex - 1);
    state.flipped = false;
    loadStudio();
  });
  const nextBtn = el("button", "بعدی", "btn-secondary");
  nextBtn.type = "button";
  nextBtn.disabled = state.cardIndex >= cards.length - 1;
  nextBtn.addEventListener("click", () => {
    state.cardIndex = Math.min(cards.length - 1, state.cardIndex + 1);
    state.flipped = false;
    loadStudio();
  });
  const knownBtn = el("button", "بلدم ✓", "btn-secondary edit-only");
  knownBtn.type = "button";
  knownBtn.addEventListener("click", () => postFlashcard(out, state, true));
  const unknownBtn = el("button", "هنوز نه", "btn-secondary edit-only");
  unknownBtn.type = "button";
  unknownBtn.addEventListener("click", () => postFlashcard(out, state, false));
  nav.append(prevBtn, nextBtn, knownBtn, unknownBtn);
  body.appendChild(nav);
}

async function postFlashcard(out, state, known) {
  const res = await fetch(
    `${studioBase()}/${out.id}/flashcards/${state.cardIndex}`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ known }),
    },
  );
  if (!res.ok) {
    showError($("studio-error"), "ثبت پیشرفت فلش‌کارت ممکن نشد.");
    return;
  }
  await loadStudio();
}

function renderQuiz(body, out) {
  const questions = out.content.questions || [];
  if (!questions.length) {
    body.appendChild(el("p", "سؤالی ساخته نشد.", "muted"));
    return;
  }
  const state = studioState.get(out.id) || { answers: {} };
  studioState.set(out.id, state);
  if (out.content.best_score !== null && out.content.best_score !== undefined) {
    body.appendChild(
      el("p", `بهترین نمره تا اینجا: ${out.content.best_score.toLocaleString("fa-IR")} از ${questions.length.toLocaleString("fa-IR")}`, "muted"),
    );
  }
  questions.forEach((question, qi) => {
    body.appendChild(el("p", `${qi + 1}. ${question.question}`));
    const opts = el("div", null, "actions");
    question.options.forEach((option, oi) => {
      const btn = el("button", option, "btn-secondary quiz-option");
      btn.type = "button";
      if (state.answers[qi] === oi) btn.classList.add("selected");
      btn.addEventListener("click", () => {
        state.answers[qi] = oi;
        loadStudio();
      });
      opts.appendChild(btn);
    });
    body.appendChild(opts);
  });
  const result = el("p", null, "muted");
  body.appendChild(result);
  const submitBtn = el("button", "ثبت پاسخ‌ها و دیدن نمره", "edit-only");
  submitBtn.type = "button";
  submitBtn.addEventListener("click", async () => {
    const answers = questions.map((_, qi) => state.answers[qi] ?? 0);
    const res = await fetch(`${studioBase()}/${out.id}/quiz/attempt`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ answers }),
    });
    if (!res.ok) {
      showError($("studio-error"), "ثبت آزمون ممکن نشد.");
      return;
    }
    const data = await res.json();
    result.textContent =
      `نمره: ${data.score.toLocaleString("fa-IR")} از ${data.total.toLocaleString("fa-IR")} — بهترین نمره: ${data.best_score.toLocaleString("fa-IR")}`;
  });
  body.appendChild(submitBtn);
}

function slideState(out) {
  if (!studioState.has(out.id)) {
    studioState.set(out.id, { slideIndex: 0 });
  }
  return studioState.get(out.id);
}

function renderSlideNav(body, out, total) {
  const state = slideState(out);
  body.appendChild(
    el("p", `اسلاید ${state.slideIndex + 1} از ${total}`, "muted"),
  );
  const nav = el("div", null, "actions");
  const prevBtn = el("button", "قبلی", "btn-secondary");
  prevBtn.type = "button";
  prevBtn.disabled = state.slideIndex === 0;
  prevBtn.addEventListener("click", () => {
    state.slideIndex = Math.max(0, state.slideIndex - 1);
    loadStudio();
  });
  const nextBtn = el("button", "بعدی", "btn-secondary");
  nextBtn.type = "button";
  nextBtn.disabled = state.slideIndex >= total - 1;
  nextBtn.addEventListener("click", () => {
    state.slideIndex = Math.min(total - 1, state.slideIndex + 1);
    loadStudio();
  });
  nav.append(prevBtn, nextBtn);
  body.appendChild(nav);
}

function renderDataTable(body, out) {
  const c = out.content || {};
  const table = document.createElement("table");
  table.className = "data-table";
  const head = document.createElement("thead");
  const headRow = document.createElement("tr");
  for (const header of c.headers || []) {
    headRow.appendChild(el("th", header));
  }
  head.appendChild(headRow);
  table.appendChild(head);
  const tbody = document.createElement("tbody");
  for (const row of c.rows || []) {
    const tr = document.createElement("tr");
    for (const cell of row) tr.appendChild(el("td", cell));
    tbody.appendChild(tr);
  }
  table.appendChild(tbody);
  body.appendChild(table);
  for (const [label, text] of [["CSV", c.csv], ["Markdown", c.markdown]]) {
    if (!text) continue;
    const details = el("details");
    details.appendChild(el("summary", label));
    const pre = el("pre", text, "studio-code");
    details.appendChild(pre);
    body.appendChild(details);
  }
}

function renderSlideDeck(body, out) {
  const slides = out.content.slides || [];
  if (!slides.length) {
    body.appendChild(el("p", "اسلایدی ساخته نشد.", "muted"));
    return;
  }
  const state = slideState(out);
  const slide = slides[state.slideIndex];
  body.appendChild(el("h4", slide.title));
  addList(body, slide.bullets);
  if (slide.notes) {
    body.appendChild(el("p", `یادداشت سخنران: ${slide.notes}`, "muted"));
  }
  renderSlideNav(body, out, slides.length);
}

function renderReport(body, out) {
  const c = out.content || {};
  body.appendChild(el("h4", c.title));
  if (c.style) {
    body.appendChild(
      el("p", c.style === "blog" ? "سبک: مقاله وبلاگی" : "سبک: گزارش پژوهشی", "muted"),
    );
  }
  if (c.introduction) body.appendChild(el("p", c.introduction));
  for (const section of c.sections || []) {
    body.appendChild(el("h4", section.heading));
    for (const paragraph of section.paragraphs || []) {
      body.appendChild(el("p", paragraph));
    }
  }
  if (c.conclusion) {
    body.appendChild(el("h4", "جمع‌بندی"));
    body.appendChild(el("p", c.conclusion));
  }
  addSection(body, "منابع", c.sources);
}

function faDigits(value) {
  return String(value).replace(/[0-9]/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)]);
}

function renderInfographic(body, out) {
  const c = out.content || {};
  const tiles = el("div", null, "stat-tiles");
  for (const stat of c.stats || []) {
    const tile = el("div", null, "stat-tile");
    tile.appendChild(el("strong", faDigits(stat.value)));
    tile.appendChild(el("span", stat.label));
    tiles.appendChild(tile);
  }
  body.appendChild(tiles);
  for (const item of c.items || []) {
    const p = el("p");
    p.appendChild(el("strong", `${item.label}: `));
    p.appendChild(document.createTextNode(item.text));
    body.appendChild(p);
  }
  if (c.note) body.appendChild(el("p", c.note, "muted"));
}

function renderVideoReview(body, out) {
  const c = out.content || {};
  const slides = c.slides || [];
  if (c.note) body.appendChild(el("p", c.note, "muted"));
  if (!slides.length) {
    body.appendChild(el("p", "اسلایدی ساخته نشد.", "muted"));
    return;
  }
  const state = slideState(out);
  const slide = slides[state.slideIndex];
  body.appendChild(el("h4", slide.title));
  body.appendChild(el("p", slide.text));
  body.appendChild(el("p", `روایت: ${slide.narration}`, "muted"));
  renderSlideNav(body, out, slides.length);
  const row = el("div", null, "actions");
  const playBtn = el("button", "پخش روایت با صدای مرورگر");
  playBtn.type = "button";
  playBtn.addEventListener("click", () => {
    if (!("speechSynthesis" in window)) {
      showError($("studio-error"), "مرورگر تو پخش صوتی را پشتیبانی نمی‌کند.");
      return;
    }
    window.speechSynthesis.cancel();
    for (const item of slides) {
      const utterance = new SpeechSynthesisUtterance(item.narration);
      utterance.lang = "fa-IR";
      window.speechSynthesis.speak(utterance);
    }
  });
  const stopBtn = el("button", "توقف پخش", "btn-secondary");
  stopBtn.type = "button";
  stopBtn.addEventListener("click", () => {
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  });
  row.append(playBtn, stopBtn);
  body.appendChild(row);
}

function renderAudioReview(body, out) {
  const turns = out.content.turns || [];
  for (const turn of turns) {
    const p = el("p", null, "audio-turn");
    const speaker = el("strong", `${turn.speaker}: `);
    p.appendChild(speaker);
    p.appendChild(document.createTextNode(turn.text));
    body.appendChild(p);
  }
  if (out.content.note) body.appendChild(el("p", out.content.note, "muted"));
  const row = el("div", null, "actions");
  const playBtn = el("button", "پخش با صدای مرورگر");
  playBtn.type = "button";
  playBtn.addEventListener("click", () => {
    if (!("speechSynthesis" in window)) {
      showError($("studio-error"), "مرورگر تو پخش صوتی را پشتیبانی نمی‌کند.");
      return;
    }
    window.speechSynthesis.cancel();
    const voices = window.speechSynthesis.getVoices();
    const pickVoice = (speaker) => {
      const faVoices = voices.filter((v) => v.lang && v.lang.startsWith("fa"));
      const pool = faVoices.length ? faVoices : voices;
      if (!pool.length) return null;
      return speaker === "سارا" ? pool[0] : pool[pool.length - 1];
    };
    for (const turn of turns) {
      const utterance = new SpeechSynthesisUtterance(turn.text);
      utterance.lang = "fa-IR";
      const voice = pickVoice(turn.speaker);
      if (voice) utterance.voice = voice;
      utterance.pitch = turn.speaker === "سارا" ? 1.1 : 0.9;
      window.speechSynthesis.speak(utterance);
    }
  });
  const stopBtn = el("button", "توقف پخش", "btn-secondary");
  stopBtn.type = "button";
  stopBtn.addEventListener("click", () => {
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  });
  row.append(playBtn, stopBtn);
  body.appendChild(row);
}

$("studio-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentNotebook) return;
  const errorEl = $("studio-error");
  errorEl.hidden = true;
  const kind = $("studio-kind").value;
  const instruction = $("studio-instruction").value.trim();
  try {
    const res = await fetch(studioBase(), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind, custom_instruction: instruction || null }),
    });
    if (!res.ok) throw await apiError(res, "ساختن خروجی ممکن نشد.");
    $("studio-instruction").value = "";
    await loadStudio();
  } catch (err) {
    showError(errorEl, err.message);
  }
});


// Phase 7 — global search, sharing roles, notes, Markdown export.
// Server data is inserted with textContent only, like the rest of this file.

function sharesBase() {
  return `/api/notebooks/${currentNotebook.id}/shares`;
}

function notesBase() {
  return `/api/notebooks/${currentNotebook.id}/notes`;
}

function shareRoleLabel(role) {
  return role === "editor" ? "ویرایشگر" : "بیننده";
}

async function loadShares() {
  const list = $("share-list");
  if (!currentNotebook) return;
  try {
    const res = await fetch(sharesBase());
    if (!res.ok) throw await apiError(res, "بارگذاری اشتراک ممکن نشد.");
    const items = await res.json();
    list.replaceChildren();
    if (!items.length) {
      const li = document.createElement("li");
      li.className = "muted";
      li.textContent = "هنوز نقشی برای این دفترچه ثبت نشده است.";
      list.appendChild(li);
      if (!isViewerMode()) $("share-status").textContent = "";
      return;
    }
    for (const share of items) {
      const li = document.createElement("li");
      li.className = "source-item";
      const body = document.createElement("div");
      body.className = "source-body";
      const title = document.createElement("strong");
      title.textContent = `نقش ثبت‌شده: ${shareRoleLabel(share.role)}`;
      body.appendChild(title);
      const meta = document.createElement("small");
      meta.textContent =
        share.role === "viewer"
          ? "فقط خواندن — ویرایش از راه API هم رد می‌شود."
          : "خواندن و ویرایش.";
      body.appendChild(meta);
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn-danger edit-only";
      delBtn.textContent = "حذف نقش";
      delBtn.addEventListener("click", async () => {
        const del = await fetch(`${sharesBase()}/${share.id}`, {
          method: "DELETE",
        });
        if (!del.ok) {
          showError($("source-error"), "حذف نقش ممکن نشد.");
          return;
        }
        await loadShares();
      });
      li.append(body, delBtn);
      list.appendChild(li);
    }
    if (!isViewerMode()) {
      $("share-status").textContent =
        "این دفترچه با نقش بالا به اشتراک گذاشته شده است.";
    }
  } catch (err) {
    showError($("source-error"), err.message);
  }
}

$("share-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentNotebook) return;
  const errorEl = $("source-error");
  errorEl.hidden = true;
  try {
    const res = await fetch(sharesBase(), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role: $("share-role").value }),
    });
    if (!res.ok) throw await apiError(res, "ثبت نقش ممکن نشد.");
    $("share-status").textContent = "نقش اشتراک ثبت شد.";
    await loadShares();
  } catch (err) {
    showError(errorEl, err.message);
  }
});

$("viewer-toggle").addEventListener("click", async () => {
  if (!currentNotebook) return;
  const key = viewerKey();
  if (isViewerMode()) {
    localStorage.removeItem(key);
  } else {
    localStorage.setItem(key, "1");
  }
  applyViewerMode();
  await loadSources();
  await loadStudio();
});

$("action-export").addEventListener("click", () => {
  if (!currentNotebook) return;
  window.location.href = `/api/notebooks/${currentNotebook.id}/export.md`;
});

async function loadNotes() {
  const list = $("note-list");
  if (!currentNotebook) return;
  try {
    const res = await fetch(notesBase());
    if (!res.ok) throw await apiError(res, "بارگذاری یادداشت‌ها ممکن نشد.");
    const items = await res.json();
    list.replaceChildren();
    if (!items.length) {
      list.appendChild(el("li", "هنوز یادداشتی نیست.", "muted"));
      return;
    }
    for (const note of items) {
      const li = document.createElement("li");
      li.className = "source-item";
      const body = document.createElement("div");
      body.className = "source-body";
      if (note.title) {
        const title = document.createElement("strong");
        title.textContent = note.title;
        body.appendChild(title);
      }
      const content = document.createElement("small");
      content.textContent = note.content;
      body.appendChild(content);
      const convertBtn = document.createElement("button");
      convertBtn.type = "button";
      convertBtn.className = "btn-secondary edit-only";
      convertBtn.textContent = "تبدیل به منبع";
      convertBtn.addEventListener("click", async () => {
        if (!confirm("این یادداشت به منبع متنی تبدیل و از فهرست یادداشت‌ها حذف شود؟")) return;
        const res = await fetch(`${notesBase()}/${note.id}/to-source`, {
          method: "POST",
        });
        if (!res.ok) {
          showError($("source-error"), "تبدیل یادداشت ممکن نشد.");
          return;
        }
        await loadNotes();
        await loadSources();
      });
      li.append(body, convertBtn);
      list.appendChild(li);
    }
  } catch (err) {
    showError($("source-error"), err.message);
  }
}

async function copySourceToNotebook(src) {
  const errorEl = $("source-error");
  errorEl.hidden = true;
  try {
    const res = await fetch("/api/notebooks?sort=updated");
    if (!res.ok) throw await apiError(res, "بارگذاری دفترچه‌ها ممکن نشد.");
    const notebooks = await res.json();
    const targets = notebooks.filter((nb) => nb.id !== currentNotebook.id);
    if (!targets.length) {
      showError(errorEl, "دفترچه دیگری برای کپی نیست.");
      return;
    }
    const lines = targets
      .map((nb, i) => `${i + 1} — ${nb.title}`)
      .join("\n");
    const choice = prompt(`کپی «${src.title}» به کدام دفترچه؟\n${lines}`);
    if (!choice) return;
    const index = Number(choice.trim()) - 1;
    if (!Number.isInteger(index) || index < 0 || index >= targets.length) {
      showError(errorEl, "شماره دفترچه معتبر نیست.");
      return;
    }
    const copyRes = await fetch(`${sourcesBase()}/${src.id}/copy`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ target_notebook_id: targets[index].id }),
    });
    if (!copyRes.ok) throw await apiError(copyRes, "کپی منبع ممکن نشد.");
    $("custom-status").textContent =
      `منبع به دفترچه «${targets[index].title}» کپی شد.`;
  } catch (err) {
    showError(errorEl, err.message);
  }
}

$("global-search-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const errorEl = $("global-search-error");
  errorEl.hidden = true;
  const list = $("global-search-results");
  const q = $("global-search").value.trim();
  if (!q) return;
  try {
    const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
    if (!res.ok) throw await apiError(res, "جستجوی سراسری ممکن نشد.");
    const data = await res.json();
    list.replaceChildren();
    const total =
      data.notebooks.length + data.sources.length + data.notes.length;
    if (!total) {
      list.appendChild(el("li", "چیزی پیدا نشد.", "muted"));
      return;
    }
    const addGroup = (label, hits, openId) => {
      if (!hits.length) return;
      list.appendChild(el("li", `${label} (${hits.length.toLocaleString("fa-IR")})`, "muted"));
      for (const hit of hits) {
        const li = document.createElement("li");
        li.className = "source-item";
        const body = document.createElement("div");
        body.className = "source-body";
        const title = document.createElement("strong");
        title.textContent = hit.title || "(بدون عنوان)";
        body.appendChild(title);
        const meta = document.createElement("small");
        const where = hit.notebook_title
          ? `دفترچه «${hit.notebook_title}» — `
          : "";
        meta.textContent = where + (hit.snippet || hit.description || "");
        body.appendChild(meta);
        const openBtn = document.createElement("button");
        openBtn.type = "button";
        openBtn.className = "btn-secondary";
        openBtn.textContent = "باز کردن دفترچه";
        openBtn.addEventListener("click", () => openNotebook(openId(hit)));
        li.append(body, openBtn);
        list.appendChild(li);
      }
    };
    addGroup("دفترچه‌ها", data.notebooks, (hit) => hit.id);
    addGroup("منابع", data.sources, (hit) => hit.notebook_id);
    addGroup("یادداشت‌ها", data.notes, (hit) => hit.notebook_id);
  } catch (err) {
    showError(errorEl, err.message);
  }
});


applyViewMode();
loadNotebooks();

