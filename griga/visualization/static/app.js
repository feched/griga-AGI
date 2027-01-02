"use strict";

const TYPE_COLORS = {
  concept: "#63e6be",
  property: "#fbbf24",
  relation: "#a78bfa",
  intent: "#60a5fa",
  construction: "#f472b6",
  user: "#f87171",
  self: "#38bdf8",
  event: "#fb923c",
};

const TYPE_LABELS = {
  concept: "концепт",
  property: "свойство",
  relation: "отношение",
  intent: "намерение",
  construction: "конструкция",
  user: "пользователь",
  self: "Гриша",
  event: "событие",
};

const svg = d3.select("#graph");
const container = svg.append("g");
const linkLayer = container.append("g");
const nodeLayer = container.append("g");

let width = 800;
let height = 600;
let simulation = null;
// Живой режим: сохраняем позиции узлов между опросами и не дёргаем
// раскладку, если граф не изменился.
let positions = new Map();
let lastSignature = "";
let loading = false;
let dragging = false;
// Текущий мир: null — общий, "self" — Гриша, UUID — личный подграф (M28).
let currentScope = null;
const POLL_INTERVAL_MS = 2500;

const zoom = d3
  .zoom()
  .scaleExtent([0.15, 4])
  .on("zoom", (event) => container.attr("transform", event.transform));

svg.call(zoom);

function measure() {
  const rect = svg.node().getBoundingClientRect();
  width = Math.max(320, rect.width);
  height = Math.max(240, rect.height);
}

function scopeQuery(scope) {
  return scope ? `?owner_id=${encodeURIComponent(scope)}` : "";
}

function updateViewButtons() {
  document.querySelectorAll("[data-scope]").forEach((button) => {
    const value = button.dataset.scope;
    const scope = value === "global" ? null : value;
    button.classList.toggle("active", scope === currentScope);
  });
}

async function switchView(scope) {
  const next = scope || null;
  if (next === currentScope) return;
  currentScope = next;
  lastSignature = "";
  positions.clear();
  if (simulation) {
    simulation.stop();
    simulation = null;
  }
  updateViewButtons();
  await load();
}

function colorFor(type) {
  return TYPE_COLORS[type] || "#8b98b8";
}

function radiusFor(node) {
  if (!node.active) return 8;
  return 10 + Math.min(1, node.activation) * 22;
}

function showError(message) {
  const box = document.getElementById("error");
  box.textContent = message;
  box.hidden = !message;
  if (message) {
    window.clearTimeout(showError._timer);
    showError._timer = window.setTimeout(() => {
      box.hidden = true;
    }, 5000);
  }
}

function updateStats(data) {
  const meta = data.meta || {};
  const nodesCount = meta.node_count ?? 0;
  document.getElementById("stat-nodes").textContent = meta.truncated
    ? `показано ${nodesCount} из ${meta.total_node_count ?? nodesCount}`
    : nodesCount;
  document.getElementById("stat-edges").textContent = meta.edge_count ?? 0;
  document.getElementById("stat-active").textContent = meta.active_count ?? 0;
  document.getElementById("stat-threshold").textContent =
    data.threshold ? data.threshold.toFixed(2) : "—";
  document.getElementById("stat-topk").textContent = data.top_k || "—";

  const updated = document.getElementById("stat-updated");
  if (updated) {
    const at = data.generated_at ? new Date(data.generated_at) : null;
    updated.textContent =
      at && !Number.isNaN(at.getTime())
        ? at.toLocaleTimeString("ru-RU")
        : "—";
  }

  const query = document.getElementById("last-query");
  if (meta.source === "dialogue") {
    query.textContent = "активация из диалога";
  } else {
    query.textContent = meta.last_query
      ? `активация от «${meta.last_query}»`
      : "нет активации";
  }
}

function signatureFor(data) {
  const nodes = data.nodes
    .map((item) =>
      [
        item.id,
        item.label,
        item.group,
        item.active ? 1 : 0,
        (item.activation || 0).toFixed(3),
      ].join(":")
    )
    .sort();
  const edges = data.edges
    .map((item) =>
      [
        item.id,
        item.active ? 1 : 0,
        (item.weight || 0).toFixed(3),
        item.label || "",
      ].join(":")
    )
    .sort();
  return `${nodes.join("|")}||${edges.join("|")}`;
}

function updateLegend(data) {
  const types = Array.from(new Set(data.nodes.map((node) => node.group)));
  const list = document.getElementById("legend");
  list.innerHTML = "";
  const ordered = types.length ? types : Object.keys(TYPE_LABELS);
  ordered.forEach((type) => {
    const item = document.createElement("li");
    const swatch = document.createElement("span");
    swatch.className = "swatch";
    swatch.style.background = colorFor(type);
    const label = document.createElement("span");
    label.textContent = TYPE_LABELS[type] || type;
    item.append(swatch, label);
    list.append(item);
  });
}

function render(data) {
  updateStats(data);
  document.getElementById("empty").hidden = data.nodes.length > 0;

  // Ничего не изменилось — не перезапускаем раскладку каждые 2.5 с.
  const signature = signatureFor(data);
  if (signature === lastSignature) return;
  lastSignature = signature;

  updateLegend(data);

  if (simulation) {
    simulation.nodes().forEach((item) => {
      if (Number.isFinite(item.x) && Number.isFinite(item.y)) {
        positions.set(item.id, { x: item.x, y: item.y });
      }
    });
    simulation.stop();
    simulation = null;
  }
  linkLayer.selectAll("*").remove();
  nodeLayer.selectAll("*").remove();
  if (!data.nodes.length) return;

  const nodes = data.nodes.map((node) => {
    const saved = positions.get(node.id);
    return saved ? { ...node, x: saved.x, y: saved.y } : { ...node };
  });
  const currentIds = new Set(nodes.map((node) => node.id));
  for (const id of positions.keys()) {
    if (!currentIds.has(id)) positions.delete(id);
  }
  const hadPositions = nodes.some((item) => Number.isFinite(item.x));
  const links = data.edges.map((edge) => ({ ...edge }));

  simulation = d3
    .forceSimulation(nodes)
    .force(
      "link",
      d3
        .forceLink(links)
        .id((node) => node.id)
        .distance((link) => 70 + (1 - link.weight) * 90)
        .strength(0.55)
    )
    .force("charge", d3.forceManyBody().strength(-320))
    .force("center", d3.forceCenter(width / 2, height / 2))
    .force(
      "collide",
      d3.forceCollide().radius((node) => radiusFor(node) + 20)
    )
    .force("x", d3.forceX(width / 2).strength(0.03))
    .force("y", d3.forceY(height / 2).strength(0.03));

  if (hadPositions) {
    // Старые узлы остаются на местах, новые подстраиваются мягко.
    simulation.alpha(0.25).restart();
  }

  const link = linkLayer
    .selectAll("line")
    .data(links)
    .join("line")
    .attr("class", (edge) => (edge.active ? "link active" : "link"))
    .attr("stroke-width", (edge) => 1 + edge.weight * 4);

  link
    .append("title")
    .text(
      (edge) =>
        `${edge.relation} · вес ${edge.weight.toFixed(2)}${
          edge.label ? ` · ${edge.label}` : ""
        }`
    );

  const node = nodeLayer
    .selectAll("g")
    .data(nodes)
    .join("g")
    .attr("class", "node")
    .style("cursor", "pointer")
    .call(dragBehavior(simulation));

  node
    .append("circle")
    .attr("r", (item) => radiusFor(item))
    .attr("fill", (item) => colorFor(item.group))
    .attr("fill-opacity", (item) => (item.active ? 0.95 : 0.55))
    .attr("stroke", (item) => (item.active ? "#ffffff" : "rgba(10,15,30,0.9)"))
    .attr("stroke-width", (item) => (item.active ? 2.5 : 1.5))
    .append("title")
    .text((item) => {
      const typeLabel = TYPE_LABELS[item.group] || item.group;
      const parts = [item.label];
      if (typeLabel && typeLabel !== item.label) parts.push(typeLabel);
      const meta = item.metadata || {};
      if (meta.date) parts.push(meta.date);
      if (meta.time) parts.push(meta.time);
      if (item.active) parts.push(`A=${item.activation.toFixed(2)}`);
      return parts.join(" · ");
    });

  node
    .append("text")
    .attr("class", "node-label")
    .attr("dy", (item) => radiusFor(item) + 14)
    .attr("text-anchor", "middle")
    .text((item) => item.label);

  let dragged = false;
  node.on("click", (event, item) => {
    if (dragged) {
      dragged = false;
      return;
    }
    event.stopPropagation();
    activate(item.label);
  });

  simulation.on("tick", () => {
    link
      .attr("x1", (edge) => edge.source.x)
      .attr("y1", (edge) => edge.source.y)
      .attr("x2", (edge) => edge.target.x)
      .attr("y2", (edge) => edge.target.y);

    node.attr(
      "transform",
      (item) => `translate(${item.x},${item.y})`
    );

    nodes.forEach((item) => {
      if (Number.isFinite(item.x) && Number.isFinite(item.y)) {
        positions.set(item.id, { x: item.x, y: item.y });
      }
    });
  });

  function dragBehavior(sim) {
    return d3
      .drag()
      .on("start", (event, item) => {
        dragging = true;
        dragged = false;
        if (!event.active) sim.alphaTarget(0.25).restart();
        item.fx = item.x;
        item.fy = item.y;
      })
      .on("drag", (event, item) => {
        dragged = true;
        item.fx = event.x;
        item.fy = event.y;
      })
      .on("end", (event, item) => {
        dragging = false;
        if (!event.active) sim.alphaTarget(0);
        item.fx = null;
        item.fy = null;
      });
  }
}

async function fetchJson(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body = await response.json();
      if (body.error) detail = body.error;
    } catch (ignored) {
      // тело не JSON — оставляем код
    }
    throw new Error(detail);
  }
  return response.json();
}

async function load(url = `/api/graph${scopeQuery(currentScope)}`) {
  if (loading) return;
  loading = true;
  try {
    const data = await fetchJson(url);
    const reloadError = data.meta && data.meta.reload_error;
    showError(reloadError ? `Граф не обновился: ${reloadError}` : "");
    render(data);
  } catch (error) {
    showError(`Не удалось загрузить граф: ${error.message}`);
  } finally {
    loading = false;
  }
}

async function activate(name) {
  const value = (name || "").trim();
  if (!value) return;
  const params = new URLSearchParams({ node: value });
  if (currentScope) params.set("owner_id", currentScope);
  try {
    const data = await fetchJson(`/api/activate?${params.toString()}`);
    showError("");
    render(data);
  } catch (error) {
    showError(`Узел не активирован: ${error.message}`);
  }
}

async function reset() {
  try {
    const data = await fetchJson(
      `/api/reset${scopeQuery(currentScope)}`,
      { method: "POST" }
    );
    showError("");
    render(data);
  } catch (error) {
    showError(`Сброс не удался: ${error.message}`);
  }
}

async function loadUsers() {
  const list = document.getElementById("admin-users");
  list.innerHTML = "";
  try {
    const users = await fetchJson("/api/users");
    if (!users.length) {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = "Пользователей пока нет.";
      list.append(empty);
      return;
    }
    users.forEach((user) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "view-button";
      button.dataset.scope = user.id;
      button.textContent = `👤 ${user.name}`;
      button.addEventListener("click", () => switchView(user.id));
      list.append(button);
    });
    updateViewButtons();
  } catch (error) {
    const failed = document.createElement("p");
    failed.className = "muted";
    failed.textContent = `Не удалось загрузить пользователей: ${error.message}`;
    list.append(failed);
  }
}

function initAdmin() {
  const params = new URLSearchParams(window.location.search);
  if (params.get("admin") !== "true") return;
  document.getElementById("admin-panel").hidden = false;
  loadUsers();
}

document.getElementById("search-form").addEventListener("submit", (event) => {
  event.preventDefault();
  activate(document.getElementById("search-input").value);
});

document.getElementById("refresh").addEventListener("click", () => load());
document.getElementById("reset").addEventListener("click", () => reset());
document
  .getElementById("view-global")
  .addEventListener("click", () => switchView(null));
document
  .getElementById("view-self")
  .addEventListener("click", () => switchView("self"));
const allButton = document.getElementById("view-all");
if (allButton) {
  allButton.addEventListener("click", () => switchView("all"));
}
const liveButton = document.getElementById("view-live");
if (liveButton) {
  liveButton.addEventListener("click", () => switchView("live"));
}

window.addEventListener("resize", () => {
  measure();
  if (simulation) {
    simulation
      .force("center", d3.forceCenter(width / 2, height / 2))
      .force("x", d3.forceX(width / 2).strength(0.03))
      .force("y", d3.forceY(height / 2).strength(0.03))
      .alpha(0.3)
      .restart();
  }
});

measure();
const initialOwner = new URLSearchParams(window.location.search).get(
  "owner_id"
);
if (initialOwner && initialOwner !== "global") {
  currentScope = initialOwner;
}
updateViewButtons();
initAdmin();
load();

// Живой режим: граф в окне обновляется сам, пока идёт диалог в другом
// окне. Пока вкладка скрыта или тащат узел — опрос пропускаем.
window.setInterval(() => {
  if (document.hidden || dragging) return;
  load();
}, POLL_INTERVAL_MS);
