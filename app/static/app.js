/* papierkram – Frontend-Logik (vanilla JavaScript, kein Build-Schritt) */

"use strict";

// Inline-SVG-Symbole je Kategorie (keine externen Ressourcen)
const ICONS = {
  inbox: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/></svg>',
  invoice: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="16" y2="17"/></svg>',
  letter: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="4" width="20" height="16" rx="2"/><polyline points="22 6 12 13 2 6"/></svg>',
  medical: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2v20M2 12h20"/><circle cx="12" cy="12" r="10"/></svg>',
  authority: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 21h18M5 21V10M19 21V10M9 21V10M15 21V10M2 10h20L12 3z"/></svg>',
  review: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>',
};

const state = {
  documents: [],
  categories: [],
  activeFilter: "alle",
  aiConfigured: false,
  searchActive: false,
  searchSnippets: {},
  selected: new Set(),      // Multi-Select: Dokument-IDs
  duplicateIds: new Set(),  // markierte Duplikate
  version: "",              // Datenstand fuer die Ordnerueberwachung
};

const els = {
  list: document.getElementById("document-list"),
  filterGroup: document.getElementById("filter-group"),
  message: document.getElementById("message"),
  refreshBtn: document.getElementById("refresh-btn"),
  duplicatesBtn: document.getElementById("duplicates-btn"),
  searchInput: document.getElementById("search-input"),
  modal: document.getElementById("preview-modal"),
  modalTitle: document.getElementById("preview-title"),
  previewPages: document.getElementById("preview-pages"),
  loginOverlay: document.getElementById("login-overlay"),
  loginForm: document.getElementById("login-form"),
  loginToken: document.getElementById("login-token"),
  loginError: document.getElementById("login-error"),
  bulkBar: document.getElementById("bulk-bar"),
  bulkCount: document.getElementById("bulk-count"),
  bulkKeyword: document.getElementById("bulk-keyword"),
  bulkCategory: document.getElementById("bulk-category"),
  bulkMove: document.getElementById("bulk-move"),
  bulkCancel: document.getElementById("bulk-cancel"),
};

/* ---------- Hilfsfunktionen ---------- */

function showMessage(text, type) {
  els.message.textContent = text;
  els.message.className = "message " + type;
  els.message.hidden = false;
  clearTimeout(showMessage._timer);
  showMessage._timer = setTimeout(() => { els.message.hidden = true; }, 6000);
}

function formatDate(isoString) {
  const date = new Date(isoString);
  return date.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" }) +
    ", " + date.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" }) + " Uhr";
}

function formatSize(bytes) {
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

function categoryByKey(key) {
  return state.categories.find((c) => c.key === key);
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

// Schlagwort aus einem Dateinamen JJJJ_MM_TT_schlagwort.pdf herauslesen
function extractKeyword(filename) {
  const match = filename.match(/^\d{4}_\d{2}_\d{2}_(.+)\.[^.]+$/);
  return match ? match[1].replace(/_/g, " ") : "";
}

// Fälligkeits-Info: Status und Anzeigetext
function dueInfo(due) {
  if (!due) return null;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const dueDate = new Date(due + "T00:00:00");
  if (isNaN(dueDate)) return null;
  const days = Math.round((dueDate - today) / 86400000);
  const label = dueDate.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" });
  if (days < 0) return { cls: "overdue", text: "Überfällig seit " + label };
  if (days === 0) return { cls: "soon", text: "Fällig heute" };
  if (days <= 14) return { cls: "soon", text: "Fällig am " + label };
  return { cls: "later", text: "Fällig am " + label };
}

/* ---------- API ---------- */

async function apiFetch(url, options) {
  const response = await fetch(url, options);
  let data = null;
  try { data = await response.json(); } catch (e) { /* kein JSON */ }
  if (!response.ok) {
    const detail = data && data.detail ? data.detail : "Unerwarteter Fehler (" + response.status + ").";
    const error = new Error(detail);
    error.status = response.status;
    if (response.status === 401) showLogin();
    throw error;
  }
  return data;
}

/* ---------- Login ---------- */

function showLogin() {
  els.loginOverlay.hidden = false;
  els.loginToken.focus();
}

function hideLogin() {
  els.loginOverlay.hidden = true;
  els.loginError.hidden = true;
  els.loginToken.value = "";
}

els.loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const candidate = els.loginToken.value.trim();
  if (!candidate) return;
  try {
    const response = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token: candidate }),
    });
    if (!response.ok) throw new Error("Login fehlgeschlagen");
    hideLogin();
    await startApp();
  } catch (error) {
    els.loginError.textContent = "Zugangscode nicht korrekt. Bitte erneut versuchen.";
    els.loginError.hidden = false;
  }
});

/* ---------- Daten laden ---------- */

async function loadCategories() {
  state.categories = await apiFetch("/api/categories");
  renderFilters();
  renderBulkCategoryOptions();
}

async function loadDocuments() {
  try {
    state.documents = await apiFetch("/api/documents");
    // Auswahl auf noch existente Dokumente begrenzen
    const ids = new Set(state.documents.map((d) => d.id));
    state.selected = new Set([...state.selected].filter((id) => ids.has(id)));
    renderDocuments();
    updateBulkBar();
  } catch (error) {
    els.list.innerHTML = '<p class="empty-state">Die Dokumente konnten nicht geladen werden: ' +
      escapeHtml(error.message) + "</p>";
  }
}

/* ---------- Suche ---------- */

let searchTimer = null;

async function runSearch(query) {
  if (!query.trim()) {
    state.searchActive = false;
    state.searchSnippets = {};
    renderDocuments();
    return;
  }
  try {
    const result = await apiFetch("/api/search?q=" + encodeURIComponent(query));
    state.searchActive = true;
    state.searchSnippets = {};
    result.results.forEach((doc) => {
      state.searchSnippets[doc.id] = doc.snippet;
    });
    renderDocuments();
  } catch (error) {
    showMessage("Suche fehlgeschlagen: " + error.message, "error");
  }
}

/* ---------- Ordnerueberwachung (Polling) ---------- */

async function pollVersion() {
  if (document.visibilityState !== "visible") return;
  if (!els.modal.hidden) return; // nicht waehrend der Vorschau neu laden
  // Nicht mitten in einer Eingabe neu laden
  if (document.querySelector(".card-edit:not([hidden])")) return;
  if (state.selected.size > 0) return;
  try {
    const result = await apiFetch("/api/version");
    if (state.version && result.version !== state.version) {
      state.version = result.version;
      await loadDocuments();
    } else {
      state.version = result.version;
    }
  } catch (error) { /* Polling-Fehler ignorieren */ }
}

/* ---------- Darstellung ---------- */

function renderFilters() {
  const filters = [{ key: "alle", label: "Alle" }]
    .concat(state.categories)
    .concat([{ key: "faellig", label: "Fälligkeiten" }]);
  els.filterGroup.innerHTML = "";
  filters.forEach((filter) => {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "filter-chip" + (state.activeFilter === filter.key ? " active" : "");
    chip.textContent = filter.label;
    chip.addEventListener("click", () => {
      state.activeFilter = filter.key;
      renderFilters();
      renderDocuments();
    });
    els.filterGroup.appendChild(chip);
  });
}

function renderDocuments() {
  let visible;
  if (state.activeFilter === "faellig") {
    visible = state.documents
      .filter((d) => d.due)
      .sort((a, b) => a.due.localeCompare(b.due));
  } else if (state.activeFilter === "alle") {
    visible = state.documents;
  } else {
    visible = state.documents.filter((d) => d.category_key === state.activeFilter);
  }

  if (state.searchActive) {
    visible = visible.filter((d) => d.id in state.searchSnippets);
  }

  if (visible.length === 0) {
    if (state.searchActive) {
      els.list.innerHTML = '<p class="empty-state">Keine Dokumente gefunden, die zum Suchbegriff passen.</p>';
    } else if (state.activeFilter === "faellig") {
      els.list.innerHTML = '<p class="empty-state">Keine Fälligkeiten hinterlegt. ' +
        "Öffne bei einem Dokument „Bearbeiten“ und trage ein Datum ein.</p>";
    } else {
      els.list.innerHTML = '<p class="empty-state">Keine PDF-Dokumente gefunden. ' +
        "Lege PDFs in den Ordner <code>Inbox</code>, um zu starten.</p>";
    }
    return;
  }

  els.list.innerHTML = "";
  visible.forEach((doc) => els.list.appendChild(buildCard(doc)));
}

function buildCard(doc) {
  const category = categoryByKey(doc.category_key) || { icon: "inbox", label: doc.category_label };
  const card = document.createElement("article");
  card.className = "document-card";

  const targets = state.categories.filter((c) => c.key !== doc.category_key);
  const optionsHtml = targets
    .map((c) => '<option value="' + c.key + '">' + escapeHtml(c.label) + "</option>")
    .join("");

  const due = dueInfo(doc.due);
  const isSelected = state.selected.has(doc.id);
  const isDuplicate = state.duplicateIds.has(doc.id);

  card.innerHTML =
    '<div class="doc-top">' +
      '<input type="checkbox" class="doc-check" aria-label="Dokument auswählen"' + (isSelected ? " checked" : "") + ">" +
      '<svg class="doc-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>' +
      "<div>" +
        '<h3 class="doc-name">' + escapeHtml(doc.filename) + "</h3>" +
        '<p class="doc-meta">' + formatDate(doc.modified_at) + " · " + formatSize(doc.size_bytes) + "</p>" +
      "</div>" +
    "</div>" +
    (state.searchActive && state.searchSnippets[doc.id]
      ? '<p class="doc-snippet">' + escapeHtml(state.searchSnippets[doc.id]) + "</p>"
      : "") +
    (doc.note ? '<p class="doc-note">' + escapeHtml(doc.note) + "</p>" : "") +
    '<div class="badges-row">' +
      '<span class="category-badge cat-' + doc.category_key + '">' + ICONS[category.icon] + escapeHtml(doc.category_label) + "</span>" +
      (due ? '<span class="due-badge ' + due.cls + '">' + escapeHtml(due.text) + "</span>" : "") +
      (isDuplicate ? '<span class="dup-badge">⚠ Mögliches Duplikat</span>' : "") +
    "</div>" +
    '<div class="doc-actions">' +
      '<div class="move-row">' +
        '<input class="input-keyword" type="text" placeholder="Schlagwort (z. B. debeka)" aria-label="Schlagwort vergeben" maxlength="40">' +
        '<select class="select-category" aria-label="Ziel-Kategorie wählen">' + optionsHtml + "</select>" +
        '<button class="btn btn-primary move-btn" type="button">Verschieben</button>' +
      "</div>" +
      '<div class="preview-row">' +
        '<button class="btn btn-ghost preview-btn" type="button">Vorschau</button>' +
        '<button class="btn btn-ghost edit-toggle" type="button">Bearbeiten</button>' +
        (state.aiConfigured
          ? '<button class="btn btn-ghost ai-btn" type="button" title="KI schlägt eine Kategorie vor – verschoben wird nur per Klick">KI-Vorschlag</button>'
          : "") +
      "</div>" +
      '<div class="card-edit" hidden>' +
        "<label>Notiz" +
          '<textarea class="edit-note" rows="2" placeholder="z. B. Kündigung bis 31.03.">' + escapeHtml(doc.note || "") + "</textarea>" +
        "</label>" +
        "<label>Fällig am" +
          '<input class="edit-due" type="date" value="' + escapeHtml(doc.due || "") + '">' +
        "</label>" +
        "<label>Dateiname (Schlagwort)" +
          '<input class="edit-keyword" type="text" maxlength="40" value="' + escapeHtml(extractKeyword(doc.filename)) + '" placeholder="neues Schlagwort">' +
        "</label>" +
        '<button class="btn btn-primary edit-save" type="button">Speichern</button>' +
      "</div>" +
    "</div>";

  const select = card.querySelector(".select-category");
  const keywordInput = card.querySelector(".input-keyword");
  const moveBtn = card.querySelector(".move-btn");
  const previewBtn = card.querySelector(".preview-btn");
  const aiBtn = card.querySelector(".ai-btn");
  const checkbox = card.querySelector(".doc-check");
  const editToggle = card.querySelector(".edit-toggle");
  const editSection = card.querySelector(".card-edit");
  const editSave = card.querySelector(".edit-save");

  moveBtn.addEventListener("click", () => moveDocument(doc, select.value, keywordInput.value, moveBtn));
  previewBtn.addEventListener("click", () => openPreview(doc));
  if (aiBtn) aiBtn.addEventListener("click", () => suggestCategory(doc, aiBtn));

  checkbox.addEventListener("change", () => {
    if (checkbox.checked) state.selected.add(doc.id);
    else state.selected.delete(doc.id);
    updateBulkBar();
  });

  editToggle.addEventListener("click", () => {
    editSection.hidden = !editSection.hidden;
    editToggle.textContent = editSection.hidden ? "Bearbeiten" : "Schließen";
  });

  editSave.addEventListener("click", () => saveCardEdits(doc, card, editSave));

  return card;
}

/* ---------- Aktionen ---------- */

async function moveDocument(doc, targetKey, keyword, button) {
  const target = categoryByKey(targetKey);
  if (!target) return;

  button.disabled = true;
  button.textContent = "Wird verschoben …";

  try {
    const result = await apiFetch("/api/documents/" + encodeURIComponent(doc.id) + "/move", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ category: targetKey, keyword: keyword || "" }),
    });
    const newName = result.document.filename;
    showMessage(
      "„" + newName + "“ wurde nach „" + result.document.category_label + "“ verschoben" +
      (newName !== doc.filename ? " (umbenannt nach JJJJ_MM_TT_Schlagwort)." : "."),
      "success"
    );
    await loadDocuments();
  } catch (error) {
    showMessage(error.message, "error");
    button.disabled = false;
    button.textContent = "Verschieben";
  }
}

// Speichert Notiz, Fälligkeit und ggf. neuen Dateinamen einer Karte
async function saveCardEdits(doc, card, button) {
  const note = card.querySelector(".edit-note").value;
  const due = card.querySelector(".edit-due").value;
  const keyword = card.querySelector(".edit-keyword").value.trim();

  button.disabled = true;
  button.textContent = "Wird gespeichert …";

  try {
    await apiFetch("/api/documents/" + encodeURIComponent(doc.id) + "/meta", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ note: note, due: due }),
    });

    const currentKeyword = extractKeyword(doc.filename);
    if (keyword && keyword !== currentKeyword) {
      await apiFetch("/api/documents/" + encodeURIComponent(doc.id) + "/rename", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ keyword: keyword }),
      });
    }

    showMessage("Änderungen gespeichert.", "success");
    await loadDocuments();
  } catch (error) {
    showMessage(error.message, "error");
    button.disabled = false;
    button.textContent = "Speichern";
  }
}

async function suggestCategory(doc, button) {
  const originalLabel = button.textContent;
  button.disabled = true;
  button.textContent = "KI denkt nach …";

  try {
    const result = await apiFetch(
      "/api/documents/" + encodeURIComponent(doc.id) + "/suggest",
      { method: "POST" }
    );

    if (result.status === "ok") {
      if (result.category_key === doc.category_key) {
        showMessage("Die KI bestätigt die aktuelle Kategorie („" + result.category_label + "“).", "info");
      } else {
        const card = button.closest(".document-card");
        const select = card ? card.querySelector(".select-category") : null;
        if (select) select.value = result.category_key;
        showMessage(
          "KI-Vorschlag: „" + result.category_label + "“" +
          (result.reason ? " – " + result.reason : "") +
          " Bitte prüfen und auf „Verschieben“ klicken.",
          "success"
        );
      }
    } else {
      showMessage(result.message, "info");
    }
  } catch (error) {
    showMessage(error.message, "error");
  } finally {
    button.disabled = false;
    button.textContent = originalLabel;
  }
}

/* ---------- Multi-Select ---------- */

function renderBulkCategoryOptions() {
  els.bulkCategory.innerHTML = state.categories
    .map((c) => '<option value="' + c.key + '">' + escapeHtml(c.label) + "</option>")
    .join("");
}

function updateBulkBar() {
  const count = state.selected.size;
  els.bulkBar.hidden = count === 0;
  document.body.classList.toggle("has-bulk", count > 0);
  els.bulkCount.textContent = count === 1 ? "1 ausgewählt" : count + " ausgewählt";
  els.bulkMove.textContent = count === 1 ? "Verschieben" : "Alle " + count + " verschieben";
}

els.bulkCancel.addEventListener("click", () => {
  state.selected.clear();
  renderDocuments();
  updateBulkBar();
});

els.bulkMove.addEventListener("click", async () => {
  const category = els.bulkCategory.value;
  const keyword = els.bulkKeyword.value.trim();
  const ids = [...state.selected];
  if (ids.length === 0) return;

  els.bulkMove.disabled = true;
  els.bulkMove.textContent = "Wird verschoben …";

  let succeeded = 0;
  const failures = [];
  for (const id of ids) {
    const doc = state.documents.find((d) => d.id === id);
    if (!doc) continue;
    try {
      await apiFetch("/api/documents/" + encodeURIComponent(id) + "/move", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ category: category, keyword: keyword }),
      });
      succeeded++;
    } catch (error) {
      failures.push(doc.filename + ": " + error.message);
    }
  }

  state.selected.clear();
  els.bulkKeyword.value = "";
  els.bulkMove.disabled = false;
  await loadDocuments();
  updateBulkBar();

  if (failures.length === 0) {
    showMessage(succeeded + " Dokument(e) erfolgreich verschoben.", "success");
  } else {
    showMessage(
      succeeded + " verschoben, " + failures.length + " fehlgeschlagen – " + failures.join(" | "),
      "error"
    );
  }
});

/* ---------- Duplikate ---------- */

els.duplicatesBtn.addEventListener("click", async () => {
  els.duplicatesBtn.disabled = true;
  try {
    const result = await apiFetch("/api/duplicates");
    state.duplicateIds = new Set(result.groups.flat());
    renderDocuments();
    const count = result.groups.length;
    if (count === 0) {
      showMessage("Keine Duplikate gefunden – alle Dokumente sind einzigartig.", "success");
    } else {
      showMessage(
        count + " Duplikat-Gruppe(n) gefunden – betroffene Dokumente sind mit „⚠ Mögliches Duplikat“ markiert.",
        "info"
      );
    }
  } catch (error) {
    showMessage("Duplikat-Prüfung fehlgeschlagen: " + error.message, "error");
  } finally {
    els.duplicatesBtn.disabled = false;
  }
});

/* ---------- Vorschau ---------- */

async function openPreview(doc) {
  const baseUrl = "/api/documents/" + encodeURIComponent(doc.id);
  els.modalTitle.textContent = doc.filename;
  document.getElementById("preview-open-tab").href = baseUrl + "/file";
  els.previewPages.innerHTML = '<p class="preview-loading">Vorschau wird geladen …</p>';
  els.modal.hidden = false;
  document.body.style.overflow = "hidden";

  try {
    const info = await apiFetch(baseUrl + "/pages");
    els.previewPages.innerHTML = "";
    if (!info.pages) {
      els.previewPages.innerHTML = '<p class="preview-loading">Keine Seiten gefunden.</p>';
      return;
    }
    for (let page = 1; page <= info.pages; page++) {
      const img = document.createElement("img");
      img.src = baseUrl + "/page/" + page + ".jpg";
      img.alt = "Seite " + page + " von " + info.pages;
      img.loading = "lazy";
      img.addEventListener("error", () => {
        img.replaceWith(Object.assign(document.createElement("p"), {
          className: "preview-loading",
          textContent: "Seite " + page + " konnte nicht geladen werden.",
        }));
      });
      els.previewPages.appendChild(img);
    }
  } catch (error) {
    if (error.status !== 401) {
      els.previewPages.innerHTML = '<p class="preview-loading">' +
        escapeHtml(error.message) + "</p>";
    }
  }
}

function closePreview() {
  els.modal.hidden = true;
  els.previewPages.innerHTML = ""; // Bilder freigeben
  document.body.style.overflow = "";
}

/* ---------- Initialisierung ---------- */

document.querySelectorAll("[data-close-modal]").forEach((el) => {
  el.addEventListener("click", closePreview);
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !els.modal.hidden) closePreview();
});

els.refreshBtn.addEventListener("click", async () => {
  await loadDocuments();
  showMessage("Liste aktualisiert.", "success");
});

els.searchInput.addEventListener("input", () => {
  clearTimeout(searchTimer);
  const query = els.searchInput.value;
  searchTimer = setTimeout(() => runSearch(query), 300);
});

async function startApp() {
  try {
    const health = await apiFetch("/api/health");
    state.aiConfigured = !!health.ai_configured;
    await loadCategories();
    await loadDocuments();
    const version = await apiFetch("/api/version");
    state.version = version.version;
  } catch (error) {
    if (error.status === 401) return; // Login-Dialog ist bereits sichtbar
    showMessage("Verbindung zum Server fehlgeschlagen: " + error.message, "error");
  }
}

startApp();

// Ordnerueberwachung: alle 5 Sekunden auf Aenderungen pruefen
setInterval(pollVersion, 5000);
