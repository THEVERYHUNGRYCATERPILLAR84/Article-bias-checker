/**
 * Interactive annotated text renderer with toggleable linguistic highlight layers.
 */

const CATEGORY_META = {
  loaded: { label: "Loaded / Emotional Language", cls: "hl-loaded", pillClass: "tone-low" },
  subjective: { label: "Subjective / Editorial Marker", cls: "hl-subjective", pillClass: "tone-medium-low" },
  absolutist: { label: "Absolutist / Sweeping Claim", cls: "hl-absolutist", pillClass: "tone-medium-low" },
  hedge: { label: "Hedging / Epistemic Caution", cls: "hl-hedge", pillClass: "tone-medium-high" },
  attribution: { label: "Quote / Source Attribution", cls: "hl-attribution", pillClass: "tone-high" },
};

/**
 * Render article text with interactive highlight spans into `container`.
 * Uses DOM text nodes to prevent HTML/XSS injection.
 */
export function renderAnnotatedText(container, text, spans, activeCategories, onInspectSpan = null) {
  container.innerHTML = "";
  const visibleSpans = (spans || [])
    .filter((sp) => activeCategories.has(sp.category))
    .sort((a, b) => a.start - b.start);

  const frag = document.createDocumentFragment();
  let cursor = 0;

  for (const sp of visibleSpans) {
    if (sp.start < cursor || sp.end > text.length) continue;

    if (sp.start > cursor) {
      frag.appendChild(document.createTextNode(text.slice(cursor, sp.start)));
    }

    const meta = CATEGORY_META[sp.category] || { label: sp.category, cls: "hl-loaded" };
    const mark = document.createElement("span");
    mark.className = `hl-mark ${meta.cls}`;
    mark.textContent = text.slice(sp.start, sp.end);
    mark.title = `${meta.label}: ${sp.reason}`;
    mark.tabIndex = 0;

    if (onInspectSpan) {
      const inspect = () => {
        container.querySelectorAll(".hl-mark.selected").forEach((n) => n.classList.remove("selected"));
        mark.classList.add("selected");
        onInspectSpan(sp, meta);
      };
      mark.addEventListener("click", inspect);
      mark.addEventListener("mouseenter", inspect);
      mark.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          inspect();
        }
      });
    }

    frag.appendChild(mark);
    cursor = sp.end;
  }

  if (cursor < text.length) {
    frag.appendChild(document.createTextNode(text.slice(cursor)));
  }

  container.appendChild(frag);
}

/**
 * Render details for a clicked/hovered span in the inspector panel.
 */
export function renderSpanInspector(inspectorEl, span, meta) {
  inspectorEl.innerHTML = "";

  const top = document.createElement("div");
  top.className = "inspector-top";

  const pill = document.createElement("span");
  pill.className = `verdict-badge ${meta.pillClass}`;
  pill.textContent = meta.label;

  const quote = document.createElement("span");
  quote.className = "inspector-quote";
  quote.textContent = `"${span.text}"`;

  top.appendChild(pill);
  top.appendChild(quote);

  const reason = document.createElement("div");
  reason.className = "muted";
  reason.textContent = span.reason;

  inspectorEl.appendChild(top);
  inspectorEl.appendChild(reason);
}
