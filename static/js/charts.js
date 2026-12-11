/**
 * VerityLens custom SVG visualization components (zero external chart libraries).
 */

const SVG_NS = "http://www.w3.org/2000/svg";

function el(tag, attrs = {}, text = "") {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    node.setAttribute(k, String(v));
  }
  if (text) node.textContent = text;
  return node;
}

/**
 * Render an animated-feel circular SVG radial gauge (0-100).
 */
export function renderRadialGauge(container, value, colorVar, displayText = null) {
  container.innerHTML = "";
  const clamped = Math.max(0, Math.min(100, Number(value) || 0));
  const size = 76;
  const stroke = 7;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference * (1 - clamped / 100);

  const svg = el("svg", {
    viewBox: `0 0 ${size} ${size}`,
    width: size,
    height: size,
    role: "img",
    "aria-label": `${displayText ?? clamped}`,
  });

  svg.appendChild(
    el("circle", {
      cx: size / 2,
      cy: size / 2,
      r: radius,
      fill: "none",
      stroke: "var(--surface-alt)",
      "stroke-width": stroke,
    })
  );

  svg.appendChild(
    el("circle", {
      cx: size / 2,
      cy: size / 2,
      r: radius,
      fill: "none",
      stroke: `var(${colorVar})`,
      "stroke-width": stroke,
      "stroke-linecap": "round",
      "stroke-dasharray": circumference.toFixed(2),
      "stroke-dashoffset": offset.toFixed(2),
      transform: `rotate(-90 ${size / 2} ${size / 2})`,
    })
  );

  const label = el(
    "text",
    {
      x: size / 2,
      y: size / 2 + 5,
      "text-anchor": "middle",
      fill: "var(--text)",
      "font-size": "15",
      "font-weight": "700",
      "font-family": "var(--font-mono)",
    },
    displayText !== null ? String(displayText) : String(Math.round(clamped))
  );
  svg.appendChild(label);
  container.appendChild(svg);
}

/**
 * Render a diverging sentiment polarity meter from -1.0 (Negative) to +1.0 (Positive).
 */
export function renderPolarityMeter(container, polarity) {
  container.innerHTML = "";
  const p = Math.max(-1, Math.min(1, Number(polarity) || 0));
  const width = 320;
  const height = 44;
  const barY = 12;
  const barH = 10;
  const midX = width / 2;

  const svg = el("svg", {
    viewBox: `0 0 ${width} ${height}`,
    width: "100%",
    height: height,
    role: "img",
    "aria-label": `Sentiment polarity ${p}`,
  });

  // Track
  svg.appendChild(
    el("rect", {
      x: 10,
      y: barY,
      width: width - 20,
      height: barH,
      rx: 5,
      fill: "var(--surface-alt)",
    })
  );

  // Fill from center
  const halfTrack = (width - 20) / 2;
  const fillWidth = Math.abs(p) * halfTrack;
  const fillX = p >= 0 ? midX : midX - fillWidth;
  const fillColor = p > 0.08 ? "var(--green)" : p < -0.08 ? "var(--red)" : "var(--teal)";

  if (fillWidth > 0.5) {
    svg.appendChild(
      el("rect", {
        x: fillX,
        y: barY,
        width: fillWidth,
        height: barH,
        rx: 4,
        fill: fillColor,
      })
    );
  }

  // Center neutral divider
  svg.appendChild(
    el("line", {
      x1: midX,
      y1: barY - 4,
      x2: midX,
      y2: barY + barH + 4,
      stroke: "var(--text-muted)",
      "stroke-width": 1.5,
    })
  );

  // Marker dot
  const markerX = midX + p * halfTrack;
  svg.appendChild(
    el("circle", {
      cx: markerX,
      cy: barY + barH / 2,
      r: 6,
      fill: fillColor,
      stroke: "var(--surface)",
      "stroke-width": 2,
    })
  );

  // Axis labels
  const labels = [
    { x: 10, anchor: "start", txt: "-1.0 Negative" },
    { x: midX, anchor: "middle", txt: "0.0 Neutral" },
    { x: width - 10, anchor: "end", txt: "+1.0 Positive" },
  ];
  for (const l of labels) {
    svg.appendChild(
      el(
        "text",
        {
          x: l.x,
          y: 39,
          "text-anchor": l.anchor,
          fill: "var(--text-muted)",
          "font-size": "10",
          "font-family": "var(--font-sans)",
        },
        l.txt
      )
    );
  }

  container.appendChild(svg);
}

/**
 * Render an interactive SVG Sentence-by-Sentence Emotional & Subjectivity Arc.
 */
export function renderSentenceArc(container, sentenceArc, onSelectSentence) {
  container.innerHTML = "";
  if (!sentenceArc || sentenceArc.length === 0) {
    container.innerHTML = `<p class="muted">Not enough sentences to plot an emotional arc.</p>`;
    return;
  }

  const count = sentenceArc.length;
  const padL = 42;
  const padR = 20;
  const padT = 18;
  const padB = 30;
  const width = Math.max(620, count * 46 + padL + padR);
  const height = 210;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const xFor = (i) => (count === 1 ? padL + plotW / 2 : padL + (i / (count - 1)) * plotW);
  // Polarity in [-1, 1] maps to [padT + plotH, padT]
  const yPolarity = (val) => padT + ((1 - val) / 2) * plotH;
  // Subjectivity in [0, 1] maps to [padT + plotH, padT]
  const ySubj = (val) => padT + (1 - val) * plotH;

  const svg = el("svg", {
    viewBox: `0 0 ${width} ${height}`,
    width: "100%",
    height: height,
    style: `min-width: ${Math.min(width, 620)}px; display: block;`,
  });

  // Horizontal grid lines at +1, 0, -1
  const gridLevels = [
    { y: padT, label: "+1.0" },
    { y: padT + plotH / 2, label: "0.0" },
    { y: padT + plotH, label: "-1.0" },
  ];
  for (const g of gridLevels) {
    svg.appendChild(
      el("line", {
        x1: padL,
        y1: g.y,
        x2: width - padR,
        y2: g.y,
        stroke: "var(--border)",
        "stroke-dasharray": g.label === "0.0" ? "4 3" : "none",
        "stroke-width": g.label === "0.0" ? 1.4 : 1,
      })
    );
    svg.appendChild(
      el(
        "text",
        {
          x: padL - 8,
          y: g.y + 4,
          "text-anchor": "end",
          fill: "var(--text-muted)",
          "font-size": "10",
          "font-family": "var(--font-mono)",
        },
        g.label
      )
    );
  }

  // Subjectivity area + dashed line
  const subjPoints = sentenceArc.map((s, i) => `${xFor(i).toFixed(1)},${ySubj(s.subjectivity).toFixed(1)}`);
  if (count > 1) {
    const areaD = `M ${xFor(0).toFixed(1)},${(padT + plotH).toFixed(1)} L ${subjPoints.join(" L ")} L ${xFor(count - 1).toFixed(1)},${(padT + plotH).toFixed(1)} Z`;
    svg.appendChild(
      el("path", {
        d: areaD,
        fill: "var(--amber)",
        opacity: "0.10",
      })
    );
    svg.appendChild(
      el("polyline", {
        points: subjPoints.join(" "),
        fill: "none",
        stroke: "var(--amber)",
        "stroke-width": "2",
        "stroke-dasharray": "5 4",
      })
    );
  }

  // Polarity line
  const polPoints = sentenceArc.map((s, i) => `${xFor(i).toFixed(1)},${yPolarity(s.polarity).toFixed(1)}`);
  if (count > 1) {
    svg.appendChild(
      el("polyline", {
        points: polPoints.join(" "),
        fill: "none",
        stroke: "var(--accent)",
        "stroke-width": "2.4",
      })
    );
  }

  // Interactive nodes & X-axis labels
  sentenceArc.forEach((s, i) => {
    const cx = xFor(i);
    const cyPol = yPolarity(s.polarity);
    const cySubj = ySubj(s.subjectivity);

    // X-axis sentence tick (every sentence if <= 20, else every 2nd/3rd)
    const step = count <= 20 ? 1 : Math.ceil(count / 16);
    if (i % step === 0 || i === count - 1) {
      svg.appendChild(
        el(
          "text",
          {
            x: cx,
            y: height - 8,
            "text-anchor": "middle",
            fill: "var(--text-muted)",
            "font-size": "10",
            "font-family": "var(--font-mono)",
          },
          `S${s.index}`
        )
      );
    }

    // Subjectivity small diamond/dot
    svg.appendChild(
      el("circle", {
        cx,
        cy: cySubj,
        r: 3.5,
        fill: "var(--amber)",
      })
    );

    // Polarity dot
    const dot = el("circle", {
      cx,
      cy: cyPol,
      r: 5.5,
      fill: s.polarity > 0.12 ? "var(--green)" : s.polarity < -0.12 ? "var(--red)" : "var(--accent)",
      stroke: "var(--surface)",
      "stroke-width": 2,
      style: "cursor: pointer;",
    });

    // Invisible wider hover target column
    const hit = el("rect", {
      x: cx - Math.min(20, plotW / (count * 2)),
      y: padT,
      width: Math.min(40, plotW / Math.max(1, count)),
      height: plotH,
      fill: "transparent",
      style: "cursor: pointer;",
    });

    const handleInteract = () => onSelectSentence(s);
    dot.addEventListener("mouseenter", handleInteract);
    dot.addEventListener("click", handleInteract);
    hit.addEventListener("mouseenter", handleInteract);
    hit.addEventListener("click", handleInteract);

    svg.appendChild(hit);
    svg.appendChild(dot);
  });

  container.appendChild(svg);
}
