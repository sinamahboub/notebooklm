// NotebookLM home page: notebooks (search/sort/grid-list) + notebook
// detail (sources, upload, pasted text, source guide).
// All server data is inserted with textContent only — never innerHTML —
// so source titles and extracted text cannot inject markup.

let currentNotebook = null;
let viewMode = localStorage.getItem("nb-view") || "list";

const $ = (id) => document.getElementById(id);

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
      starBtn.className = "btn-secondary";
      starBtn.textContent = src.starred ? "برداشتن نشان" : "نشان‌کردن";
      starBtn.addEventListener("click", async () => {
        await patchSource(src.id, { starred: !src.starred });
      });
      const renameBtn = document.createElement("button");
      renameBtn.type = "button";
      renameBtn.className = "btn-secondary";
      renameBtn.textContent = "تغییر نام";
      renameBtn.addEventListener("click", async () => {
        const next = prompt("نام تازه منبع:", src.title);
        if (next && next.trim() && next.trim() !== src.title) {
          await patchSource(src.id, { title: next.trim() });
        }
      });
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn-danger";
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
      actions.append(guideBtn, starBtn, renameBtn, delBtn);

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

applyViewMode();
loadNotebooks();

