"""DevRescue için etkileşimli ağ görselleri — Kişi 4, Elif Nur Aydın."""

import json
from argparse import ArgumentParser
from dataclasses import replace
from html import escape
from importlib.resources import files
from math import ceil, sqrt
from pathlib import Path

from contracts.types import GraphSnapshot, Metadata, MetricsBundle, Row, VisualBundle
from devrescue.visuals.networks import (
    AMBER,
    BLUE,
    PALETTE,
    SOCIAL_CAPTION,
    TECHNICAL_CAPTION,
    _social_positions,
)

EDGE = "rgba(51, 65, 85, 0.28)"


STYLE = """
<style>
:root {
  color-scheme: light;
  --ink: #14233b; --muted: #52637a; --border: #dce5ee; --wash: #eff4f8;
  --primary: #1d4ed8; --teal: #0f766e; --orange: #b45309;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--wash); color: var(--ink); font: 14px/1.5 "Segoe UI", system-ui, sans-serif; }
body > center, body.dashboard > .card { display: none; }
.dashboard-shell { max-width: 1480px; margin: 0 auto; padding: 0 clamp(14px, 3vw, 36px) 24px; }
.project-bar { display: flex; align-items: center; justify-content: space-between; gap: 12px;
  flex-wrap: wrap; min-height: 64px; border-bottom: 1px solid var(--border); }
.project-name { color: var(--ink); font-weight: 750; letter-spacing: -.02em; }
.project-name span { color: var(--muted); font-weight: 500; }
.graph-tabs { display: flex; gap: 4px; }
.graph-tabs a { padding: 7px 12px; color: var(--muted); text-decoration: none; border-radius: 7px; }
.graph-tabs a:hover, .graph-tabs a[aria-current="page"] { background: #dce9ff; color: #173f94; }
.graph-tabs a[aria-current="page"] { font-weight: 700; }
.graph-intro { display: flex; align-items: end; justify-content: space-between; gap: 16px;
  flex-wrap: wrap; padding: 16px 0 15px; }
.graph-intro h1 { margin: 0; font-size: clamp(23px, 3vw, 33px); line-height: 1.15; letter-spacing: -.035em; }
.graph-intro p { margin: 6px 0 0; color: var(--muted); }
.graph-stats { display: flex; flex-wrap: wrap; gap: 6px; margin: 0; padding: 0; }
.graph-stats div { display: flex; align-items: baseline; gap: 5px; border: 1px solid var(--border);
  background: #fff; border-radius: 7px; padding: 5px 8px; }
.graph-stats dt { order: 2; color: var(--muted); font-weight: 500; margin: 0; }
.graph-stats dd { font-variant-numeric: tabular-nums; font-weight: 700; margin: 0; }
.graph-content { display: grid; grid-template-columns: minmax(0, 1fr) minmax(260px, 318px);
  gap: 14px; align-items: start; }
.plot-card, .inspector { background: #fff; border: 1px solid var(--border);
  border-radius: 13px; overflow: hidden; box-shadow: 0 4px 14px #233f5810; }
.plot-toolbar { display: flex; gap: 8px; align-items: center; flex-wrap: wrap;
  padding: 11px 13px; border-bottom: 1px solid var(--border); }
.plot-toolbar select, .plot-toolbar button { min-height: 35px; border: 1px solid #c9d5e2;
  background: #fff; color: var(--ink); border-radius: 6px; padding: 5px 9px; font: inherit; }
.plot-toolbar select { flex: 1; min-width: min(180px, 100%); max-width: 100%; }
.plot-toolbar button { cursor: pointer; white-space: nowrap; }
.plot-toolbar button:hover { background: #f1f6ff; }
.plot-toolbar button:disabled { cursor: default; opacity: .55; }
.zoom-controls { display: flex; gap: 5px; }
.plot-toolbar .zoom-control { min-width: 33px; font-size: 16px; }
.plot-toolbar .view-button { background: #e9f0ff; color: #173f94; border-color: #cbdcff; font-weight: 650; }
.plot-toolbar .edge-toggle { display: flex; align-items: center; gap: 6px; color: var(--muted); margin: 0; }
[hidden] { display: none !important; }
button:focus-visible, select:focus-visible, a:focus-visible { outline: 2px solid #2563eb; outline-offset: 2px; }
.plot-caption { display: flex; align-items: center; justify-content: space-between; gap: 8px;
  flex-wrap: wrap; padding: 9px 14px; font-size: 12px; color: var(--muted); }
.plot-caption strong { color: var(--ink); }
.plot-legend { display: flex; flex-wrap: wrap; gap: 13px; }
.plot-legend span { white-space: nowrap; }
body[data-graph="technical"] .plot-card:not(.graph-focused) .plot-legend { display: none; }
.legend-dot { color: var(--primary); }
.legend-square { color: var(--orange); }
.legend-in, .legend-out {
  display: inline-block; width: 12px; height: 3px; border-radius: 2px; vertical-align: middle;
}
.legend-in { background: var(--teal); }
.legend-out { background: #4338ca; }
.plot-legend .direction { display: none; }
.graph-focused .plot-legend .direction { display: inline; }
.graph-groups { display: grid; grid-template-columns: 1fr 1fr; text-align: center;
  gap: 12px; border-top: 1px solid var(--border); padding: 9px 14px;
  font-weight: 650; font-size: 12px; }
.group-developers { color: var(--primary); }
.group-modules { color: #92400e; }
#graph-canvas.graph-technical-overview #mynetwork,
#graph-canvas.graph-social-overview #mynetwork { background: #fff; }
#graph-canvas { min-width: 0; background: #fbfdff; }
#graph-canvas #mynetwork { width: 100% !important; float: none !important; margin: 0;
  height: clamp(390px, calc(100vh - 285px), 720px) !important; border: 0 !important;
  background-image: radial-gradient(#dce6f0 1px, transparent 1px);
  background-size: 22px 22px; }
#graph-canvas #mynetwork.graph-compact { height: clamp(340px, 47vh, 460px) !important; }
.inspector-heading { padding: 14px 15px 12px; background: #f8fbff; border-bottom: 1px solid var(--border); }
.inspector-heading h2 { margin: 0; font-size: 17px; line-height: 1.35; overflow-wrap: anywhere; }
.inspector-heading p { margin: 5px 0 0; color: var(--muted); font-size: 13px; }
.inspector-list-heading { display: flex; align-items: center; justify-content: space-between;
  gap: 8px; padding: 10px 14px 7px; color: var(--muted); font-size: 12px; font-weight: 700; }
.inspector ul { list-style: none; margin: 0; padding: 0 9px 8px; max-height: min(54vh, 530px); overflow: auto; }
.inspector li + li { border-top: 1px solid #ebf0f5; }
.inspector li button { width: 100%; display: flex; justify-content: space-between; align-items: baseline;
  gap: 12px; text-align: left; border: 0; border-radius: 5px; background: #fff; color: var(--ink);
  padding: 8px 6px; cursor: pointer; font: inherit; font-size: 13px; }
.inspector li button:hover { background: #eff5ff; }
.inspector .empty-neighbors { padding: 8px 6px; color: var(--muted); }
.inspector li span { min-width: 0; overflow-wrap: anywhere; }
.inspector li strong { flex: 0 0 auto; font-size: 12px; font-variant-numeric: tabular-nums; color: #385475; }
div.vis-tooltip, .graph-overview-tooltip { z-index: 10; background: #172b4d; color: #fff; border: 0; border-radius: 8px;
  padding: 9px 12px; font: 13px/1.5 "Segoe UI", system-ui, sans-serif; white-space: pre-line;
  box-shadow: 0 6px 18px #12264240; pointer-events: none; }
.graph-overview-tooltip { position: fixed; max-width: min(280px, calc(100vw - 16px)); overflow-wrap: anywhere; }
@media (max-width: 800px) {
  .graph-content { grid-template-columns: minmax(0, 1fr); }
  #graph-canvas #mynetwork { height: clamp(340px, 49vh, 470px) !important; }
  .inspector ul { max-height: 280px; }
  .graph-intro { align-items: start; gap: 9px; }
}
@media (max-width: 1040px) {
  .graph-content:has(.graph-social-overview) { grid-template-columns: minmax(0, 1fr); }
}
</style>
"""

PANEL = """
<div class="graph-content">
  <section class="plot-card" aria-label="Etkileşimli ağ">
    <div class="plot-toolbar">
      <select id="graph-selection" aria-label="__SELECTION__"></select>
      <button id="graph-overview" class="view-button" type="button">Tüm ağ</button>
      <div class="zoom-controls">
        <button id="graph-zoom-out" class="zoom-control" type="button" aria-label="Uzaklaştır">−</button>
        <button id="graph-zoom-in" class="zoom-control" type="button" aria-label="Yakınlaştır">+</button>
      </div>
      <button id="graph-fit" type="button">Sığdır</button>
      <label class="edge-toggle" id="graph-edge-toggle" hidden>
        <input type="checkbox" id="graph-all-edges"><span id="graph-edge-toggle-label">Tüm çizgiler</span>
      </label>
    </div>
    <div class="plot-caption">
      <strong id="graph-view-summary" aria-live="polite"></strong>
      <div class="plot-legend">__LEGEND__</div>
    </div>
    <div id="graph-canvas" aria-label="Düğümleri sürükleyip yakınlaştırılabilen ağ">
      <div id="graph-groups" class="graph-groups" hidden>
        <span class="group-developers">● Geliştiriciler</span>
        <span class="group-modules">■ Modüller</span>
      </div>
    </div>
  </section>
  <aside class="inspector" aria-label="Seçili düğümün bağlantıları">
    <div class="inspector-heading">
      <h2 id="graph-name"></h2>
      <p id="graph-summary" aria-live="polite"></p>
    </div>
    <div class="inspector-list-heading" id="graph-list-heading" hidden>
      <span id="graph-neighbor-kind"></span><span id="graph-weight-label"></span>
    </div>
    <ul id="graph-neighbors"></ul>
  </aside>
</div>
"""

EXPLORER = """
{
    const social = document.body.dataset.graph === "social";
    const allNodes = nodes.get();
    const allEdges = edges.get();
    const byId = new Map(allNodes.map(node => [node.id, node]));
    const edgeTitles = new Map(allEdges.map(edge => [edge.id, edge.title]));
    const adjacency = new Map(allNodes.map(node => [node.id, new Map()]));
    function addNeighbor(node, neighbor, edge) {
        const links = adjacency.get(node);
        if (!links.has(neighbor)) links.set(neighbor, []);
        links.get(neighbor).push(edge);
    }
    for (const edge of allEdges) {
        addNeighbor(edge.from, edge.to, edge);
        if (edge.from !== edge.to) addNeighbor(edge.to, edge.from, edge);
    }

    const element = id => document.getElementById("graph-" + id);
    const selection = element("selection");
    const overview = element("overview");
    const title = element("name");
    const summary = element("summary");
    const neighbors = element("neighbors");
    const listHeading = element("list-heading");
    const neighborKind = element("neighbor-kind");
    const edgeToggle = element("edge-toggle");
    const allEdgesControl = element("all-edges");
    const viewSummary = element("view-summary");
    const canvas = element("canvas");
    const plotCard = canvas.closest(".plot-card");
    const formatCount = new Intl.NumberFormat("tr-TR");
    const groups = [];
    if (!social) {
        for (const [kind, tint, border] of [
            ["Geliştirici", "#eff6ff", "#dce9fb"],
            ["Modül", "#fff7ed", "#f4e3ce"],
        ]) {
            const group = allNodes.filter(node => node.kind === kind);
            const x = group.map(node => node.x);
            const y = group.map(node => node.y);
            if (group.length) groups.push({left: Math.min(...x), right: Math.max(...x),
                top: Math.min(...y), bottom: Math.max(...y), tint, border});
        }
    }
    let inspected = null;
    canvas.append(container);
    const tooltip = document.createElement("div");
    if (social) {
        allEdgesControl.checked = true;
        element("edge-toggle-label").textContent = "Bağlantıları göster";
        tooltip.className = "graph-overview-tooltip";
        tooltip.hidden = true;
        tooltip.setAttribute("role", "tooltip");
        canvas.append(tooltip);
        container.addEventListener("pointermove", event => {
            if (!canvas.classList.contains("graph-social-overview") || event.buttons) {
                tooltip.hidden = true;
                return;
            }
            const rect = container.getBoundingClientRect();
            const pointer = {x: event.clientX - rect.left, y: event.clientY - rect.top};
            const node = byId.get(network.getNodeAt(pointer));
            const edgeId = node ? undefined : network.getEdgeAt(pointer);
            const edge = edgeId === undefined ? null : edges.get(edgeId);
            const text = node ? node.title : edge && !edge.hidden ? edgeTitles.get(edgeId) : "";
            tooltip.hidden = !text;
            if (!text) return;
            tooltip.textContent = text;
            tooltip.style.left = Math.max(8, Math.min(
                event.clientX + 12, window.innerWidth - tooltip.offsetWidth - 8
            )) + "px";
            tooltip.style.top = Math.max(8, Math.min(
                event.clientY + 12, window.innerHeight - tooltip.offsetHeight - 8
            )) + "px";
        });
        container.addEventListener("pointerleave", () => { tooltip.hidden = true; });
        network.on("dragStart", () => { tooltip.hidden = true; });
    }
    selection.add(new Option("Tüm ağ", ""));
    for (const kind of social ? ["Geliştirici"] : ["Geliştirici", "Modül"]) {
        const options = document.createElement("optgroup");
        options.label = kind === "Geliştirici" ? "Geliştiriciler" : "Modüller";
        const group = allNodes.filter(node => node.kind === kind)
            .sort((a, b) => a.displayName.localeCompare(b.displayName, "tr"));
        for (const node of group) options.append(new Option(node.displayName, node.id));
        selection.add(options);
    }
    element("weight-label").textContent = social ? "Yorum sayısı" : "Katkı sayısı";

    const fit = () => requestAnimationFrame(() => {
        network.redraw();
        network.fit({animation: false});
        if (canvas.classList.contains("graph-social-overview")) {
            network.moveTo({position: network.getViewPosition(), scale: network.getScale() * 0.94,
                animation: false});
        } else if (container.classList.contains("graph-compact") && network.getScale() > 1.15) {
            network.moveTo({position: network.getViewPosition(), scale: 1.15, animation: false});
        }
    });
    new ResizeObserver(fit).observe(container);
    network.on("beforeDrawing", context => {
        if (canvas.classList.contains("graph-technical-overview")) {
            context.save();
            for (const group of groups) {
                context.beginPath();
                context.roundRect(group.left - 17, group.top - 17,
                    group.right - group.left + 34, group.bottom - group.top + 34, 14);
                context.fillStyle = group.tint;
                context.strokeStyle = group.border;
                context.lineWidth = 1;
                context.fill();
                context.stroke();
            }
            context.restore();
        }
    });

    function describeLinks(id) {
        return Array.from(adjacency.get(id), ([neighbor, links]) => {
            let incoming = 0;
            let outgoing = 0;
            for (const edge of links) {
                if (edge.from === id) outgoing += edge.contributions;
                else incoming += edge.contributions;
            }
            return {id: neighbor, edges: links, incoming, outgoing, total: incoming + outgoing};
        }).sort((a, b) => b.total - a.total ||
            byId.get(a.id).displayName.localeCompare(byId.get(b.id).displayName, "tr"));
    }

    function appendNeighbor(link) {
        const row = document.createElement("li");
        const button = document.createElement("button");
        button.type = "button";
        const label = document.createElement("span");
        label.textContent = byId.get(link.id).displayName;
        const count = document.createElement("strong");
        count.textContent = social
            ? [link.incoming && "Gelen " + formatCount.format(link.incoming),
               link.outgoing && "Giden " + formatCount.format(link.outgoing)].filter(Boolean).join(" · ")
            : formatCount.format(link.total);
        button.append(label, count);
        button.addEventListener("click", () => {
            show(link.id);
            selection.focus({preventScroll: true});
        });
        row.append(button);
        neighbors.append(row);
    }

    function show(id) {
        const focus = byId.get(id);
        plotCard.classList.toggle("graph-focused", Boolean(focus));
        tooltip.hidden = true;
        canvas.classList.toggle("graph-social-overview", social && !focus);
        canvas.classList.toggle("graph-technical-overview", !social && !focus);
        if (social) network.setOptions({interaction: {hoverConnectedEdges: Boolean(focus)}});
        selection.value = focus ? id : "";
        overview.disabled = !focus;
        listHeading.hidden = !focus;
        edgeToggle.hidden = Boolean(focus);
        element("groups").hidden = social || Boolean(focus);
        inspected = null;
        const compact = Boolean(focus && adjacency.get(id).size <= 6);
        container.classList.toggle("graph-compact", compact);
        neighbors.replaceChildren();
        let visibleNodes = allNodes;
        let visibleEdges;
        if (focus) {
            const linked = describeLinks(id);
            const total = linked.reduce((sum, link) => sum + link.total, 0);
            const kind = focus.kind === "Modül" ? "geliştirici" : social ? "geliştirici" : "modül";
            title.textContent = focus.displayName;
            summary.textContent = social
                ? "Louvain topluluğu " + focus.community + " · PageRank " +
                    focus.pagerank.toLocaleString("tr-TR", {minimumFractionDigits: 4, maximumFractionDigits: 4}) +
                    " · " + formatCount.format(total) + " yorum"
                : focus.kind + " · " + formatCount.format(linked.length) + " " + kind +
                    " · " + formatCount.format(total) + " toplam katkı";
            neighborKind.textContent = kind === "modül" ? "Modül" : "Geliştirici";
            visibleNodes = [{...focus, x: 0, y: 0, size: compact ? 17 : 21}];
            visibleEdges = linked.flatMap(link => link.edges.map(edge => ({
                ...edge,
                color: {
                    color: social ? (edge.to === id ? "#0f766e" : "#4338ca") : "#849ab4",
                    opacity: social ? 0.72 : 0.8,
                },
            })));

            const innerCount = linked.length > 20 ? 10 : linked.length;
            linked.forEach((link, index) => {
                const outer = index >= innerCount;
                const offset = outer ? index - innerCount : index;
                const count = outer ? linked.length - innerCount : innerCount;
                const angle = (compact ? 0 : -Math.PI / 2) + (2 * Math.PI * offset / count) +
                    (outer ? Math.PI / count : 0);
                const neighbor = byId.get(link.id);
                visibleNodes.push({
                    ...neighbor, x: (compact ? 165 : outer ? 430 : 260) * Math.cos(angle),
                    y: (compact ? 120 : outer ? 300 : 190) * Math.sin(angle),
                    size: social ? neighbor.size : 7 + Math.min(9, Math.sqrt(link.total)),
                });
                appendNeighbor(link);
            });
            if (!linked.length) {
                const empty = document.createElement("li");
                empty.className = "empty-neighbors";
                empty.textContent = "Bu düğümün kayıtlı bağlantısı yok.";
                neighbors.append(empty);
            }
        } else {
            showOverviewDetails();
            if (social) visibleNodes = allNodes.map(node => ({...node, title: undefined, size: 0.66 * node.size}));
            visibleEdges = allEdges.map(edge => ({...edge, ...overviewEdgeStyle(edge)}));
        }
        viewSummary.textContent = !visibleNodes.length ? "Ağ boş" : focus
            ? formatCount.format(visibleNodes.length) + " düğüm · " +
                formatCount.format(visibleEdges.length) + " bağlantı"
            : overviewSummary(visibleEdges.filter(edge => !edge.hidden).length);

        network.unselectAll();
        edges.clear();
        nodes.clear();
        nodes.add(visibleNodes);
        edges.add(visibleEdges);
        fit();
    }

    function overviewSummary(visible) {
        const count = formatCount.format(visible);
        if (social) {
            const connections = allEdgesControl.checked ? count + " yönlü bağlantı" : "bağlantılar gizli";
            return formatCount.format(allNodes.length) + " düğüm · " + connections;
        }
        const suffix = allEdgesControl.checked ? count + " çizgi"
            : inspected ? count + " seçili bağlantı"
            : count + " öne çıkan bağlantı";
        return formatCount.format(allNodes.length) + " düğüm · " + suffix;
    }

    function showOverviewDetails() {
        const node = byId.get(inspected);
        neighbors.replaceChildren();
        listHeading.hidden = !node;
        if (!node) {
            title.textContent = social ? "Sosyal ağın tamamı" : "Teknik ağın tamamı";
            summary.textContent = social
                ? "Okun üzerine gelince yorum sayısını görebilirsin. " +
                    "Bir geliştiricinin bağlantılarını ayrı incelemek için düğümüne tıkla."
                : "İlk görünümde her geliştiricinin en çok katkı verdiği modül gösterilir. " +
                    "Bir düğümün üzerine gelerek bağlantılarını incele.";
            return;
        }
        const linked = describeLinks(node.id);
        const total = linked.reduce((sum, link) => sum + link.total, 0);
        title.textContent = node.displayName;
        summary.textContent = node.kind + " · " + formatCount.format(linked.length) +
            " bağlantı · " + formatCount.format(total) + " toplam katkı";
        neighborKind.textContent = node.kind === "Modül" ? "Geliştirici" : "Modül";
        linked.forEach(appendNeighbor);
    }

    function overviewEdgeStyle(edge) {
        if (social) {
            const color = "#64748b";
            return {
                hidden: !allEdgesControl.checked,
                title: undefined,
                width: Math.min(1.3, 0.55 + Math.sqrt(edge.contributions) / 5),
                color: {color, hover: "#334155", highlight: "#334155", inherit: false,
                    opacity: 0.43},
                arrows: {to: {enabled: true, scaleFactor: 0.55}},
                smooth: adjacency.get(edge.from).get(edge.to).length > 1
                    ? {...edge.smooth, roundness: 0.28} : false,
            };
        }
        const incident = edge.from === inspected || edge.to === inspected;
        const preview = !inspected && edge.primary;
        const emphasized = preview && !allEdgesControl.checked;
        return {
            hidden: !incident && !preview && !allEdgesControl.checked,
            width: incident ? edge.width : emphasized ? 0.85 : 0.6,
            color: {
                color: incident ? "#315c9e" : "#7b90a8",
                opacity: incident ? 0.8 : emphasized ? 0.36 : 0.16,
            },
        };
    }

    function updateOverviewEdges() {
        if (selection.value) return;
        const links = allEdges.map(edge => ({id: edge.id, ...overviewEdgeStyle(edge)}));
        edges.update(links);
        if (!social) {
            const connected = adjacency.get(inspected);
            nodes.update(allNodes.map(node => ({
                id: node.id, opacity: !inspected || node.id === inspected || connected.has(node.id) ? 1 : 0.33,
            })));
            showOverviewDetails();
        }
        viewSummary.textContent = overviewSummary(links.filter(edge => !edge.hidden).length);
    }

    selection.addEventListener("change", () => show(selection.value));
    overview.addEventListener("click", () => show(""));
    allEdgesControl.addEventListener("change", updateOverviewEdges);
    element("fit").addEventListener("click", fit);
    function zoom(factor) {
        const scale = Math.max(0.1, Math.min(8, network.getScale() * factor));
        network.moveTo({position: network.getViewPosition(), scale, animation: false});
    }
    element("zoom-out").addEventListener("click", () => zoom(1 / 1.25));
    element("zoom-in").addEventListener("click", () => zoom(1.25));
    network.on("hoverNode", event => {
        if (social || selection.value || inspected === event.node) return;
        inspected = event.node;
        updateOverviewEdges();
    });
    network.on("click", event => {
        if (event.nodes.length && event.nodes[0] !== selection.value) show(event.nodes[0]);
        if (!social && !event.nodes.length && !event.edges.length && !selection.value) {
            inspected = null;
            updateOverviewEdges();
        }
    });
    const initial = allNodes.filter(node => adjacency.get(node.id).size &&
        (social || node.kind === "Modül")).sort((a, b) =>
        (social ? b.pagerank - a.pagerank : adjacency.get(b.id).size - adjacency.get(a.id).size) ||
        a.displayName.localeCompare(b.displayName, "tr"))[0];
    show(initial?.id || "");
}
"""


def _pyvis_network(graph: Row, *, directed: bool):
    try:
        from pyvis.network import Network
    except ModuleNotFoundError as exc:
        if exc.name != "pyvis":
            raise
        raise RuntimeError("Ayrı PyVis HTML dosyaları için pyvis==0.3.2 kurulmalıdır.") from exc

    network = Network(
        height="76vh", width="100%", directed=directed, cdn_resources="in_line"
    )
    network.set_options(json.dumps({
        "physics": {"enabled": False},
        "interaction": {
            "hover": True, "tooltipDelay": 120, "dragNodes": True,
            "dragView": True, "zoomView": True, "navigationButtons": False,
        },
        "nodes": {"font": {"face": "Arial", "size": 14, "color": "#0f172a"}},
        "edges": {"hoverWidth": 2, "selectionWidth": 2, "smooth": False},
        "layout": {"improvedLayout": False},
    }))
    for node in graph["nodes"]:
        options = {key: value for key, value in node.items() if key != "id"}
        network.add_node(node["id"], **options)
    for edge in graph["edges"]:
        options = {key: value for key, value in edge.items() if key not in {"from", "to"}}
        network.add_edge(edge["from"], edge["to"], **options)
    return network


def _window_label(metadata: Metadata) -> str:
    end = (metadata.window_end or metadata.analysis_cutoff).isoformat().replace("+00:00", "Z")
    if metadata.purpose == "historical":
        return f"H(C) · Arşiv başlangıcı → {end} (hariç)"
    if metadata.purpose == "technical_active" and metadata.window_start is not None:
        start = metadata.window_start.isoformat().replace("+00:00", "Z")
        return f"R12(C) · {start} → {end} (hariç)"
    raise ValueError("Ağ görseli için geçerli bir H(C) veya R12(C) dönemi gerekli.")


def _write_page(network, path, title, description, stats, legend, *, window, technical=False):
    page = network.generate_html(notebook=False)
    anchor = "network = new vis.Network(container, data, options);"
    if not all(token in page for token in (anchor, "<head>", "</head>", "<body>")):
        raise RuntimeError("PyVis HTML şablonu beklenen biçimde değil.")
    safe_window = escape(window)
    social_current = "" if technical else ' aria-current="page"'
    technical_current = ' aria-current="page"' if technical else ""
    stat_items = "".join(
        f"<div><dt>{label}</dt><dd>{value:,}</dd></div>"
        for label, value in stats
    )
    label = "Geliştirici veya modül seç" if technical else "Geliştirici seç"
    body = (
        '<main class="dashboard-shell">'
        '<header class="project-bar"><span class="project-name">DevRescue <span>/ RxJava</span></span>'
        '<nav class="graph-tabs" aria-label="Ağ seçimi">'
        f'<a href="social_network.html"{social_current}>Sosyal ağ</a>'
        f'<a href="technical_network.html"{technical_current}>Teknik ağ</a></nav></header>'
        f'<section class="graph-intro"><div><h1>{title}</h1><p>{description}</p>'
        f'<p>{safe_window}</p></div>'
        f'<dl class="graph-stats">{stat_items}</dl></section>'
        + PANEL.replace("__SELECTION__", label).replace("__LEGEND__", legend)
        + "</main>"
    )
    page = page.replace("<html>", '<html lang="tr">', 1)
    page = page.replace(
        "<head>", f'<head><meta charset="utf-8"><meta name="viewport" '
        f'content="width=device-width, initial-scale=1"><title>{title} · RxJava</title>', 1,
    )
    page = page.replace("</head>", STYLE + "</head>", 1)
    kind = "technical" if technical else "social"
    opening = f'<body class="dashboard" data-graph="{kind}" data-window="{safe_window}">' + body
    page = page.replace("<body>", opening, 1)
    page = page.replace(anchor, anchor + EXPLORER, 1)
    path.write_text(page, encoding="utf-8")


def _social_graph_data(snapshot: GraphSnapshot, metrics: MetricsBundle) -> Row:
    ranks = {row["developer_id"]: row["pagerank"] for row in metrics.developer_metrics}
    groups = metrics.community_id
    max_rank = max(ranks.values(), default=0) or 1
    positions = _social_positions(snapshot)

    nodes = []
    edges = []
    for developer in snapshot.social_nodes:
        name = developer.removeprefix("dev:")
        group = groups[developer]
        x, y = positions[developer]
        nodes.append(dict(
            id=developer,
            label=" ",
            title=f"{name}\nTopluluk {group}\nPageRank: {ranks[developer]:.4f}",
            displayName=name, kind="Geliştirici", community=group, pagerank=ranks[developer],
            shape="dot", color=PALETTE[(group - 1) % len(PALETTE)], borderWidth=0,
            size=6 + 15 * sqrt(ranks[developer] / max_rank), x=float(x), y=0.83 * float(y),
        ))
    for edge in snapshot.social_edges:
        source, target, weight = edge["src"], edge["dst"], edge["weight"]
        edges.append(dict(
            {"from": source, "to": target}, arrows={"to": {"enabled": True, "scaleFactor": 0.62}},
            title=f"{source.removeprefix('dev:')} → {target.removeprefix('dev:')}\n{weight} yorum",
            contributions=weight, width=min(2.6, 0.75 + sqrt(weight) / 3), color=EDGE,
            smooth={"enabled": True, "type": "curvedCW", "roundness": 0.12},
        ))
    return {"nodes": nodes, "edges": edges, "window": _window_label(snapshot.metadata)}


def _render_social(snapshot: GraphSnapshot, metrics: MetricsBundle, path: Path) -> None:
    graph = _social_graph_data(snapshot, metrics)
    _write_page(
        _pyvis_network(graph, directed=True), path, "Sosyal etkileşim ağı",
        "Oklar yorum yapan geliştiriciden pull request sahibine gider.",
        (("geliştirici", len(snapshot.social_nodes)), ("yönlü bağlantı", len(snapshot.social_edges)),
         ("Louvain topluluğu", len(set(metrics.community_id.values())))),
        '<span>Düğüm rengi: topluluk</span><span>Düğüm boyutu: PageRank</span>'
        '<span class="direction"><b class="legend-in" aria-hidden="true"></b> Gelen yorum</span>'
        '<span class="direction"><b class="legend-out" aria-hidden="true"></b> Giden yorum</span>',
        window=graph["window"],
    )


def _technical_graph_data(snapshot: GraphSnapshot) -> Row:
    developers = {item: 0 for item in snapshot.technical_developers}
    modules = {item: 0 for item in snapshot.modules}

    strongest_by_developer = {}
    for edge in snapshot.technical_edges:
        developer, module, weight = edge["developer_id"], edge["module_id"], edge["weight"]
        developers[developer] += weight
        modules[module] += weight
        contribution = (-weight, module)
        current = strongest_by_developer.get(developer)
        if current is None or contribution < current:
            strongest_by_developer[developer] = contribution

    module_order = sorted(modules, key=lambda item: (-modules[item], item))
    module_rank = {item: index for index, item in enumerate(module_order)}
    developer_targets = {
        developer: module_rank[module]
        for developer, (_, module) in strongest_by_developer.items()
    }
    developer_order = sorted(
        developers,
        key=lambda item: (developer_targets.get(item, len(modules)), -developers[item], item),
    )

    nodes = []
    edges = []
    for totals, ordered, kind, prefix, shape, color, center_x in (
        (developers, developer_order, "Geliştirici", "dev:", "dot", BLUE, -220),
        (modules, module_order, "Modül", "module:", "square", AMBER, 220),
    ):
        maximum = max(totals.values(), default=0) or 1
        columns = min(6, max(1, ceil(sqrt(len(ordered) / 1.8))))
        rows = ceil(len(ordered) / columns)
        for index, item in enumerate(ordered):
            name = item.removeprefix(prefix)
            row, column = divmod(index, columns)
            x = center_x + 44 * (column - (columns - 1) / 2)
            y = 44 * (row - (rows - 1) / 2)
            counterpart = "Tüm modüllerdeki katkı" if kind == "Geliştirici" else "Tüm geliştiricilerin katkısı"
            nodes.append(dict(
                id=f"{kind}:{item}",
                label=" ",
                title=f"{name} · {kind}\n{counterpart}: {totals[item]}",
                displayName=name, kind=kind, x=float(x), y=float(y),
                shape=shape, color=color, borderWidth=0,
                size=5 + 6 * sqrt(totals[item] / maximum),
            ))

    for edge in snapshot.technical_edges:
        developer, module, weight = edge["developer_id"], edge["module_id"], edge["weight"]
        edges.append(dict(
            {"from": f"Geliştirici:{developer}", "to": f"Modül:{module}"},
            title=f"{developer.removeprefix('dev:')} — {module.removeprefix('module:')}\n"
                  f"Bu modüldeki katkı: {weight} commit",
            contributions=weight, width=min(4, 0.7 + sqrt(weight) / 3), color=EDGE,
            primary=module == strongest_by_developer[developer][1],
        ))
    return {"nodes": nodes, "edges": edges, "window": _window_label(snapshot.metadata)}


def _render_technical(snapshot: GraphSnapshot, path: Path) -> None:
    graph = _technical_graph_data(snapshot)
    _write_page(
        _pyvis_network(graph, directed=False), path, "Teknik katkı ağı",
        "Bir geliştiricinin hangi modüllere katkı verdiğini incele.",
        (("geliştirici", len(snapshot.technical_developers)), ("modül", len(snapshot.modules)),
         ("katkı bağlantısı", len(snapshot.technical_edges))),
        '<span><b class="legend-dot">●</b> Geliştirici</span>'
        '<span><b class="legend-square">■</b> Modül</span><span>Çizgi kalınlığı: katkı sayısı</span>',
        window=graph["window"], technical=True,
    )


def render_interactive_networks(
    snapshot: GraphSnapshot, metrics: MetricsBundle, output_dir: Path,
    *, technical_snapshot: GraphSnapshot | None = None,
) -> VisualBundle:
    """Aynı ağ verisinden tarayıcıda açılan iki etkileşimli HTML üret."""
    output_dir.mkdir(parents=True, exist_ok=True)
    social = output_dir / "social_network.html"
    technical = output_dir / "technical_network.html"
    _render_social(snapshot, metrics, social)
    technical_view = technical_snapshot or snapshot
    _render_technical(technical_view, technical)
    return VisualBundle(
        metadata=snapshot.metadata,
        files=(social, technical),
        captions=(SOCIAL_CAPTION, f"{TECHNICAL_CAPTION} {_window_label(technical_view.metadata)}"),
    )


def render_network_preview(
    snapshot: GraphSnapshot, metrics: MetricsBundle, output_dir: Path,
    *, technical_snapshot: GraphSnapshot | None = None,
) -> Path:
    """Sosyal ve teknik ağları tek, çevrimdışı 2B/3B HTML dosyasına yerleştir."""
    template = files("devrescue.visuals").joinpath("network_preview.html").read_text(encoding="utf-8")
    graphs = {
        "social": _social_graph_data(snapshot, metrics),
        "technical": _technical_graph_data(technical_snapshot or snapshot),
    }
    payload = json.dumps(graphs, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    marker = '<script type="application/json" id="embedded-graphs">'
    if marker + "{}" not in template:
        raise RuntimeError("Ağ önizleme şablonunun veri alanı bulunamadı.")
    path = output_dir / "DevRescue_RxJava_Aglari.html"
    output_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(template.replace(marker + "{}", marker + payload, 1), encoding="utf-8")
    return path


def main() -> None:
    from devrescue.analysis.metrics import compute_metrics
    from devrescue.config import ConfigError, load_config
    from devrescue.context import subtract_calendar_months
    from devrescue.data.asof import get_events_asof
    from devrescue.data.canonical_identity import IDENTITY_POLICY
    from devrescue.data.raw_io import RawInputError, load_events
    from devrescue.graphs.builders import build_snapshot

    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("config/default.json"), help="Proje ayarlarının JSON yolu."
    )
    parser.add_argument(
        "--technical-period", choices=("H", "R12"), default="H",
        help="Teknik ağ dönemi. H tüm geçmişi, R12 son 12 takvim ayını gösterir.",
    )
    outputs = parser.add_mutually_exclusive_group()
    outputs.add_argument(
        "--technical-only",
        action="store_true",
        help="Yalnızca teknik ağın HTML dosyasını oluştur.",
    )
    outputs.add_argument(
        "--social-only",
        action="store_true",
        help="Yalnızca sosyal ağın HTML dosyasını oluştur.",
    )
    outputs.add_argument(
        "--preview",
        action="store_true",
        help="Sosyal ve teknik ağları tek bir koyu temalı 2B/3B HTML dosyasına yaz.",
    )
    args = parser.parse_args()
    try:
        config = load_config(args.config)
        if (config.values.get("identity_policy", IDENTITY_POLICY) == IDENTITY_POLICY
                and "sha_reference_dir" not in config.values):
            reference = config.root.parent / "devrescue-data-share" / "sha-reference-v1"
            config = replace(config, values={**config.values, "sha_reference_dir": str(reference)})
        events = get_events_asof(load_events(config), config.cutoff)
    except (ConfigError, RawInputError) as exc:
        parser.exit(1, f"{exc}\n")

    snapshot = build_snapshot(events, None, config.cutoff, "historical")
    technical_view = snapshot
    if not args.social_only and args.technical_period == "R12":
        start = subtract_calendar_months(config.cutoff, config.values["risk_months"])
        technical_view = build_snapshot(events, start, config.cutoff, "technical_active")
    output = config.resolve("artifact_dir") / "rxjava-interactive"
    output.mkdir(parents=True, exist_ok=True)

    if args.technical_only:
        path = output / "technical_network.html"
        _render_technical(technical_view, path)
        print(f"HTML oluşturuldu: {path}")
    elif args.social_only:
        path = output / "social_network.html"
        _render_social(snapshot, compute_metrics(snapshot), path)
        print(f"HTML oluşturuldu: {path}")
    elif args.preview:
        path = render_network_preview(
            snapshot, compute_metrics(snapshot), output, technical_snapshot=technical_view
        )
        print(f"HTML oluşturuldu: {path}")
    else:
        visuals = render_interactive_networks(
            snapshot, compute_metrics(snapshot), output, technical_snapshot=technical_view
        )
        for path in visuals.files:
            print(f"HTML oluşturuldu: {path}")


if __name__ == "__main__":
    main()
