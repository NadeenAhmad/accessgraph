"use strict";

const $ = (id) => document.getElementById(id);
const filters = ["filter-app", "filter-type"];
const sideLabels = {clean: "Clean", seeded: "Seeded"};
const assetLabels = {dom: "DOM / HTML", ax: "AX snapshot", context: "Semantic context"};
const state = {cases: [], apps: {}, statistics: null, selection: null, request: 0};
const live = {session: null, checking: true, pending: "", error: "", revision: 0, render: null};

function el(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

async function request(url, as = "json") {
  const response = await fetch(url);
  if (!response.ok) throw new Error("Recorded data unavailable.");
  return response[as]();
}

function showView(view, focus = true) {
  const isCases = view === "cases";
  $("coverage").hidden = isCases;
  $("case-view").hidden = !isCases;
  $("show-cases").setAttribute("aria-pressed", isCases);
  $("show-coverage").setAttribute("aria-pressed", !isCases);
  if (focus) $(isCases ? "case-browser-title" : "coverage-title").focus();
}

function options(id, entries) {
  const select = $(id);
  select.add(new Option("All", ""));
  for (const [value, label] of entries) select.add(new Option(label, value));
}

function resetFilters() {
  $("case-search").value = "";
  filters.forEach((id) => { $(id).value = ""; });
}

function renderCases() {
  const query = $("case-search").value.trim().toLowerCase();
  const [app, family] = filters.map((id) => $(id).value);
  const rows = state.cases.filter((c) =>
    (!app || c.application === app) && (!family || c.violation_type === family) &&
    [c.case_id, c.description, c.violation_type, state.apps[c.application],
      ...(c.affected_element?.locators || [])].some((v) => String(v).toLowerCase().includes(query)));
  $("case-count").textContent = rows.length ? rows.length + (rows.length === 1 ? " case" : " cases") : "No matching cases.";
  $("case-list").replaceChildren(...rows.map((row) => {
    const li = el("li");
    const button = el("button", undefined, "case-row");
    button.type = "button";
    if (row.case_id === state.selection) button.setAttribute("aria-current", "true");
    button.append(el("span", row.case_id, "case-id"), el("span", row.description),
      el("span", [state.apps[row.application], row.violation_type].join(" / "), "case-meta"));
    button.onclick = () => selectCase(row.case_id);
    li.append(button);
    return li;
  }));
}

function table(labels, rows) {
  const t = el("table");
  const headings = t.createTHead().insertRow();
  for (const label of labels) {
    const head = el("th", label);
    head.scope = "col";
    headings.append(head);
  }
  const body = t.createTBody();
  for (const [label, ...cells] of rows) {
    const row = body.insertRow();
    const head = el("th", label);
    head.scope = "row";
    row.append(head);
    for (const cell of cells) {
      const td = row.insertCell();
      if (cell instanceof Node) td.append(cell);
      else td.textContent = cell;
    }
  }
  return t;
}

function renderMatrix() {
  const stats = state.statistics;
  const values = stats.application_by_family;
  const apps = Object.keys(state.apps);
  const rows = Object.entries(values).map(([family, counts]) => [
    family, ...apps.map((app) => {
      const n = counts[app] || 0;
      if (!n) return 0;
      const button = el("button", n, "matrix-cell");
      button.type = "button";
      button.setAttribute("aria-label", n + " cases: " + state.apps[app] + ", " + family);
      button.onclick = () => {
        resetFilters();
        $("filter-app").value = app;
        $("filter-type").value = family;
        renderCases();
        showView("cases");
      };
      return button;
    }), Object.values(counts).reduce((a, b) => a + b, 0),
  ]);
  $("matrix").replaceChildren(table(["Family", ...apps.map((a) => state.apps[a]), "Total"], rows));
}

function renderCoverage(release) {
  const s = state.statistics;
  $("release").textContent = "Release " + release.release_version + " / Schema " + release.schema_version;
  $("coverage-status").textContent = "";
  const percent = (record) => record.percent_of_dataset.toFixed(2) + "%";
  const values = [
    ["Researcher-accepted cases", s.total],
    ["Applications", Object.keys(s.applications).length],
    ["Violation families", Object.keys(s.violation_types).length],
  ];
  $("metrics").replaceChildren(...values.map(([label, value]) => {
    const item = el("div", undefined, "metric");
    item.append(el("strong", value), el("span", label));
    return item;
  }));
  $("apps").replaceChildren(table(["Application", "Cases", "Share"],
    Object.entries(s.applications).map(([app, r]) => [state.apps[app], r.count, percent(r)])));
  $("families").replaceChildren(table(["Family", "Cases", "Share"],
    Object.entries(s.violation_types).map(([family, r]) =>
      [family, r.count, percent(r)])));
  renderMatrix();
}

function lazyText(label, url, format = "text", extract = (value) => value) {
  const disclosure = el("details");
  const output = el("pre");
  output.setAttribute("aria-live", "polite");
  output.tabIndex = 0;
  disclosure.append(el("summary", label), output);
  disclosure.addEventListener("toggle", async function load() {
    if (!disclosure.open) return;
    disclosure.removeEventListener("toggle", load);
    output.textContent = "Loading evidence...";
    try {
      output.textContent = extract(await request(url, format));
    } catch {
      output.textContent = "Recorded evidence unavailable.";
    }
  });
  return disclosure;
}

function transition(run) {
  if (!run.transition) return null;
  const data = run.transition;
  const label = (id) => run.states.find((item) => item.id === id)?.route || id;
  const action = data.action || {};
  const type = action.type;
  const identity = typeof action === "string" ? action : [
    type && type.charAt(0).toUpperCase() + type.slice(1),
    action.accessible_name || action.text || action.selector || action.data_testid,
  ].filter(Boolean).join(": ");
  const steps = el("dl", undefined, "transition");
  for (const [term, value] of [
    ["Source", label(data.source_state)],
    ["Action", identity],
    ["Destination", data.destination_route || label(data.destination_state)],
  ]) {
    const step = el("div");
    if (steps.childElementCount) {
      const arrow = el("span", "\u2192", "transition-arrow");
      arrow.setAttribute("aria-hidden", "true");
      step.append(arrow);
    }
    step.append(el("dt", term), el("dd", value || "Not recorded"));
    steps.append(step);
  }
  return steps;
}

function stateEvidence(record, side, capture) {
  const section = el("section");
  section.append(el("h4", capture ? capture + " capture" :
    [record.id, record.route, record.benchmark_state_id].filter(Boolean).join(" / ")));
  if (record.title) section.append(el("p", record.title, "muted"));
  if (record.observed) {
    const observed = el("p", record.observed.label + ": ");
    observed.append(el("strong", record.observed.value));
    section.append(observed);
  }
  for (const {locator, attributes} of record.observed_attributes || []) {
    const row = el("p", locator + ": ");
    const values = Object.entries(attributes).map(([key, value]) => key + "=" + JSON.stringify(value));
    row.append(el("strong", values.join(", ") || "No matching attribute recorded."));
    section.append(row);
  }
  const figure = el("figure");
  const img = el("img");
  img.alt = side + (capture ? " " + capture.toLowerCase() : "") +
    " screenshot, " + (record.route || record.id);
  img.loading = "lazy";
  img.onerror = () => img.replaceWith(el("p", "Screenshot unavailable.", "muted"));
  img.src = record.assets.screenshot;
  const image = el("div", undefined, "screenshot");
  image.append(img);
  figure.append(image);
  if (capture === "Destination" || capture === "Source and destination") {
    const fullSize = el("a", "View full-size destination screenshot");
    fullSize.href = record.assets.screenshot;
    fullSize.target = "_blank";
    fullSize.rel = "noopener";
    img.addEventListener("error", () => fullSize.remove());
    figure.append(fullSize);
  }
  if (record.affected?.length && !record.observed) {
    const toggle = el("input");
    toggle.type = "checkbox";
    toggle.disabled = !record.highlight;
    const label = el("label", undefined, "inline");
    label.append(toggle, document.createTextNode(" Show affected element"));
    figure.append(label);
    const caption = el("figcaption", "Affected element: " + record.affected.join(", "), "muted");
    if (record.highlight) {
      const box = record.highlight;
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      const rect = document.createElementNS(svg.namespaceURI, "rect");
      for (const key of ["x", "y", "width", "height"]) rect.setAttribute(key, box[key]);
      svg.setAttribute("viewBox", [0, 0, box.image_width, box.image_height].join(" "));
      svg.setAttribute("aria-hidden", "true");
      svg.classList.add("target-overlay");
      svg.setAttribute("hidden", "");
      svg.append(rect);
      image.append(svg);
      caption.textContent = "Affected element: " + box.label + " (" + record.affected.join(", ") + ")";
      toggle.onchange = () => svg.toggleAttribute("hidden", !toggle.checked);
      img.addEventListener("error", () => { toggle.disabled = true; svg.remove(); });
    } else {
      caption.append(document.createTextNode(". No verified screenshot coordinates."));
    }
    figure.append(caption);
  }
  section.append(figure, ...Object.entries(assetLabels).map(([key, title]) => lazyText(title, record.assets[key])));
  return section;
}

function addRun(container, run, title) {
  const sequence = transition(run);
  if (sequence) container.append(sequence);
  for (const record of run.states) {
    const source = record.id === run.transition?.source_state;
    const destination = record.id === run.transition?.destination_state;
    const capture = source && destination ? "Source and destination" :
      source ? "Source" : destination ? "Destination" : null;
    container.append(stateEvidence(record, title, capture));
  }
  for (const [key, url] of Object.entries(run.files)) {
    container.append(lazyText(key === "graph" ? "Recorded graph" : "Recorded transitions", url));
  }
}

function addMedia(container, media) {
  const section = el("section");
  section.append(el("h3", "Multimedia evidence"));
  if (media.identity) {
    section.append(el("p", [media.identity.path, media.identity.sha256].filter(Boolean).join(" / "), "muted"));
  }
  const status = el("p");
  status.setAttribute("role", "status");
  if (media.video) {
    const video = el("video");
    video.controls = true;
    video.preload = "metadata";
    video.setAttribute("aria-label", "Recorded video");
    video.onerror = () => { status.textContent = "Recorded video unavailable or failed integrity verification."; };
    for (const [side, url] of Object.entries(media.captions)) {
      const track = el("track");
      track.kind = "captions";
      track.label = sideLabels[side];
      track.src = url;
      video.append(track);
    }
    video.src = media.video;
    section.append(video);
  } else {
    status.textContent = "Recorded video unavailable.";
  }
  section.append(status);
  for (const [side, url] of Object.entries(media.captions)) {
    section.append(lazyText(sideLabels[side] + " caption cues", url));
  }
  if (media.narration) section.append(lazyText("Narration / transcript", media.narration, "json",
    (data) => data.reference_transcript || data.transcript || JSON.stringify(data, null, 2)));
  container.append(section);
}

async function refreshLive() {
  if (live.pending) return;
  const revision = ++live.revision;
  live.checking = true;
  live.render?.();
  const session = await request("/api/live").catch(() => null);
  if (revision !== live.revision) return;
  live.session = session;
  live.checking = false;
  live.render?.();
}

async function changeLive(caseId, mode) {
  if (live.pending) return;
  ++live.revision;
  live.checking = false;
  live.error = "";
  live.pending = mode ? "Starting " + mode + " SPA..." : "Stopping application...";
  live.render?.();
  try {
    const response = await fetch(mode ? "/api/live/open" : "/api/live/stop", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(mode ? {case_id: caseId, mode} : {}),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    live.session = result;
  } catch (error) {
    live.error = error.message || "Live application unavailable.";
    live.session = await request("/api/live").catch(() => null);
  } finally {
    live.pending = "";
    live.render?.();
  }
}

function liveGuidance(run) {
  const t = run.transition;
  const source = run.states.find((item) => item.id === t?.source_state) || run.states[0];
  const page = source?.title?.split(" | ")[0];
  const action = t?.action;
  const task = typeof action === "string" ? action : action?.accessible_name || action?.text;
  if (task) return (page ? "On " + page + ", activate " : "Activate ") + task + ".";
  if (source?.arrival) return "Recorded step: " + source.arrival;
  return page ? "Inspect " + page + "." : "";
}

function liveControls(container, data) {
  const caseId = data.case.case_id;
  const panel = el("section", undefined, "live-panel");
  panel.setAttribute("aria-labelledby", "live-title");
  const title = el("h3", "Live exploration");
  title.id = "live-title";
  const buttons = el("div", undefined, "live-buttons");
  const status = el("p", "Checking session...", "live-status");
  status.setAttribute("role", "status");
  const error = el("p", undefined, "live-error");
  error.setAttribute("role", "alert");
  const technical = el("details");
  const workflow = el("p");
  const profiles = el("p");
  const active = el("p");
  technical.append(el("summary", "Technical details"), workflow, profiles, active);
  for (const [side, run] of Object.entries(data.sides)) {
    const states = run.states.map((item) => run.transition ?
      item.id : [item.id, item.route, item.arrival].filter(Boolean).join(" "));
    technical.append(el("p", sideLabels[side] + ": " + states.join(" / ")));
  }
  technical.addEventListener("toggle", async () => {
    if (!technical.open || profiles.textContent) return;
    workflow.textContent = "Loading release configuration...";
    try {
      const release = await request("/api/live/" + encodeURIComponent(caseId));
      workflow.textContent = release.workflow || release.routes.join(", ");
      profiles.textContent = "Clean: " + (release.clean_profile ?? "no mutation") +
        " / Seeded: " + release.seeded_profile;
    } catch {
      workflow.textContent = "No matching live configuration could be loaded.";
    }
  });
  const label = el("label", "Variant");
  const variant = el("select");
  variant.add(new Option("Clean", "clean"));
  variant.add(new Option("Seeded", "seeded", true, true));
  label.append(variant);
  const launch = el("button", "Launch SPA");
  const stop = el("button", "Stop");
  launch.type = stop.type = "button";
  launch.onclick = async () => {
    await changeLive(caseId, variant.value);
    if (panel.isConnected && document.activeElement === document.body) {
      (stop.hidden || stop.disabled ? launch : stop).focus();
    }
  };
  stop.onclick = async () => {
    await changeLive(caseId, null);
    if (panel.isConnected && document.activeElement === document.body) {
      (stop.hidden ? variant : stop).focus();
    }
  };
  buttons.append(label, launch, stop);
  const description = el("p", "Launches the selected benchmark variant in Chromium, not an exact historical replay.");
  const unavailable = el("p");
  unavailable.hidden = true;
  const platformMessage = el("span");
  const manual = el("a", "Manual SPA setup (getting-started guide)");
  manual.href = "/getting-started.md";
  unavailable.append(platformMessage, manual);
  const managed = [description, buttons, status, error];
  panel.append(title, ...managed, unavailable);
  const guidance = Object.entries(data.sides).map(([side, run]) => [sideLabels[side], liveGuidance(run)]);
  const shared = guidance[0][1] === guidance[1][1];
  for (const [label, hint] of shared ? guidance.slice(0, 1) : guidance) {
    if (hint) {
      const step = el("p", shared ? hint : label + ": " + hint, "live-guidance");
      managed.push(step);
      panel.append(step);
    }
  }
  managed.push(technical);
  panel.append(technical);
  container.append(panel);

  live.render = () => {
    const s = live.session;
    const unsupported = s?.state === "unsupported";
    unavailable.hidden = !unsupported;
    for (const item of managed) item.hidden = unsupported;
    if (unsupported) {
      platformMessage.textContent = s.message + " ";
      variant.disabled = launch.disabled = stop.disabled = true;
      return;
    }
    const idle = ["idle", "error"].includes(s?.state) && !live.pending;
    const cleanupFailed = s?.state === "cleanup_failed";
    variant.disabled = launch.disabled = !idle;
    stop.hidden = !cleanupFailed && !["running", "stopping", "cleanup_pending"].includes(s?.state);
    stop.disabled = Boolean(live.pending) || (!cleanupFailed && !["running", "cleanup_pending"].includes(s?.state));
    stop.textContent = cleanupFailed ? "Retry cleanup" : "Stop";
    const activeVariant = [sideLabels[s?.mode], s?.case_id].filter(Boolean).join(" / ");
    const messages = {
      idle: "No live session running.", running: "Running: " + activeVariant,
      starting: "Starting: " + activeVariant, stopping: "Stopping: " + activeVariant,
      cleanup_pending: "Cleanup pending: " + activeVariant,
      cleanup_failed: "Cleanup failed: " + activeVariant,
      error: "No live session running.",
    };
    status.textContent = live.pending || (s ? messages[s.state] || s.state :
      live.checking ? "Checking session..." : "Session status unavailable.");
    error.textContent = live.error || (!live.pending && s?.message) || "";
    active.textContent = [s?.profile && "Active profile: " + s.profile, s?.url].filter(Boolean).join(" / ");
  };
  live.render();
  refreshLive();
}

async function selectCase(id, focus = true) {
  const version = ++state.request;
  state.selection = id;
  showView("cases", false);
  renderCases();
  const detail = $("detail");
  const title = $("case-detail-title");
  const status = $("detail-status");
  detail.replaceChildren();
  title.textContent = id;
  status.textContent = "Loading case...";
  if (focus) title.focus();
  const address = new URL(location.href);
  address.searchParams.set("case", id);
  history.replaceState(null, "", address);
  try {
    const data = await request("/api/cases/" + encodeURIComponent(id));
    if (state.request !== version) return;
    const c = data.case;
    const fields = el("dl", undefined, "detail-fields");
    for (const [name, value] of [
      ["Application", state.apps[c.application]], ["Violation family", c.violation_type],
      ["Affected element", c.affected_element.locators.join(", ")],
      ["Taxonomy definition", data.definition.description], ["WCAG criteria", data.definition.guidelines],
    ]) {
      if (value) fields.append(el("dt", name), el("dd", value));
    }
    const compare = el("div", undefined, "comparison");
    for (const [side, run] of Object.entries(data.sides)) {
      const panel = el("article");
      panel.append(el("h3", sideLabels[side]));
      addRun(panel, run, sideLabels[side]);
      compare.append(panel);
    }
    detail.append(el("p", c.description), fields);
    liveControls(detail, data);
    detail.append(el("h3", "Recorded comparison"), compare);
    if (data.media) addMedia(detail, data.media);
    const truth = el("section", undefined, "ground-truth");
    truth.append(el("h3", "Ground truth"), el("p", "Judgments apply only to the targeted condition."));
    for (const side of ["clean", "seeded"]) {
      truth.append(el("p", sideLabels[side] + ": " + data.annotation[side].replaceAll("_", " ")));
    }
    truth.append(el("p", data.annotation.rationale));
    detail.append(truth);
    status.textContent = "";
  } catch {
    if (version === state.request) status.textContent = "Case unavailable.";
  }
}

async function init() {
  window.addEventListener("focus", () => { if ($("live-title")) refreshLive(); });
  window.setInterval(() => {
    if ($("live-title") && !$("case-view").hidden && !document.hidden && !live.checking) refreshLive();
  }, 1500);
  $("show-coverage").onclick = () => showView("coverage");
  $("show-cases").onclick = () => showView("cases");
  $("reset").onclick = () => { resetFilters(); renderCases(); };
  $("case-search").oninput = renderCases;
  for (const id of filters) $(id).onchange = renderCases;
  try {
    const data = await request("/api/cases");
    state.cases = data.cases;
    state.apps = data.applications;
    options("filter-app", Object.entries(state.apps));
    options("filter-type", [...new Set(state.cases.map((c) => c.violation_type))].sort().map((f) => [f, f]));
    renderCases();
    const initial = new URLSearchParams(location.search).get("case");
    if (initial) selectCase(initial, false);
    const coverage = await request("/api/coverage");
    state.statistics = coverage.statistics;
    renderCoverage(coverage.release);
  } catch {
    $("coverage-status").textContent = "Dataset coverage unavailable.";
    if (!state.cases.length) $("case-count").textContent = "Case catalogue unavailable.";
  }
}

init();
