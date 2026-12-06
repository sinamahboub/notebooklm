async function loadNotebooks() {
  const list = document.getElementById("notebook-list");
  try {
    const res = await fetch("/api/notebooks");
    const items = await res.json();
    list.innerHTML = "";
    if (!items.length) {
      const li = document.createElement("li");
      li.className = "muted";
      li.textContent = "هنوز دفترچه‌ای نساخته‌ای.";
      list.appendChild(li);
      return;
    }
    for (const nb of items) {
      const li = document.createElement("li");
      const title = document.createElement("strong");
      title.textContent = (nb.pinned ? "📌 " : "") + nb.title;
      li.appendChild(title);
      if (nb.description) {
        const desc = document.createElement("small");
        desc.textContent = nb.description;
        li.appendChild(desc);
      }
      list.appendChild(li);
    }
  } catch (err) {
    list.innerHTML = "";
    const li = document.createElement("li");
    li.className = "error";
    li.textContent = "بارگذاری دفترچه‌ها ممکن نشد.";
    list.appendChild(li);
  }
}

document.getElementById("create-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const errorEl = document.getElementById("form-error");
  errorEl.hidden = true;
  const title = document.getElementById("title").value.trim();
  const description = document.getElementById("description").value.trim();
  try {
    const res = await fetch("/api/notebooks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, description: description || null }),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.detail || "ساختن دفترچه ممکن نشد.");
    }
    document.getElementById("title").value = "";
    document.getElementById("description").value = "";
    await loadNotebooks();
  } catch (err) {
    errorEl.textContent = err.message;
    errorEl.hidden = false;
  }
});

loadNotebooks();
