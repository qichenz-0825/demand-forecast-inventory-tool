"""
Builds the interactive dashboard (docs/index.html) from the latest run.

Run `python3 demand_forecast.py` first, then `python3 build_dashboard.py`.
The page is one self-contained HTML file: no server and no external libraries.
"""

import csv
import json
import os

import demand_forecast as df

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output")
DOCS = os.path.join(HERE, "docs")
HISTORY_WEEKS = 52


def read_csv(name):
    with open(os.path.join(OUT, name), newline="") as f:
        return list(csv.DictReader(f))


def main():
    history = df.gen_dataset(df.SEED)          # same sample data as the run
    acc = {r["sku"]: r for r in read_csv("forecast_accuracy.csv")}
    inv = {r["sku"]: r for r in read_csv("inventory_flags.csv")}
    fc = {}
    for r in read_csv("forecast_next8.csv"):
        fc.setdefault(r["sku"], []).append(int(r["forecast_units"]))

    skus = []
    for name, series in history.items():
        a, i = acc[name], inv[name]
        skus.append({
            "name": name,
            "history": series[-HISTORY_WEEKS:],
            "forecast": fc[name],
            "method": a["method_chosen"],
            "wape": float(a["wape_holdout_pct"]),
            "wapeBase": float(a["wape_seasonal_naive_pct"]),
            "bias": float(a["bias_pct"]),
            "onHand": int(i["on_hand_units"]),
            "need8": int(i["forecast_next8_units"]),
            "cover": float(i["weeks_of_cover"]),
            "flag": i["flag"],
        })

    brief_path = os.path.join(OUT, "planner_brief.md")
    brief = open(brief_path).read() if os.path.exists(brief_path) else ""

    robustness = None
    rob_path = os.path.join(OUT, "robustness.csv")
    if os.path.exists(rob_path):
        rows = read_csv("robustness.csv")
        robustness = {
            "n": len(rows),
            "wins": sum(r["tool_beats_baseline"] == "True" for r in rows),
            "tool": round(sum(float(r["wape_tool_pct"]) for r in rows) / len(rows), 1),
            "base": round(sum(float(r["wape_baseline_pct"]) for r in rows) / len(rows), 1),
        }

    data = {"skus": skus, "brief": brief, "robustness": robustness,
            "horizon": df.HORIZON, "stockoutBelow": 4, "overstockAbove": 16}

    os.makedirs(DOCS, exist_ok=True)
    html = TEMPLATE.replace("/*__DATA__*/null", json.dumps(data))
    with open(os.path.join(DOCS, "index.html"), "w") as f:
        f.write(html)
    print(f"Dashboard written: {os.path.join(DOCS, 'index.html')}")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Demand forecast and inventory exceptions</title>
<style>
:root {
  color-scheme: light;
  --page: #f6f6f4; --surface-1: #ffffff; --border: #e3e3e0; --grid: #ececea;
  --text-primary: #191919; --text-secondary: #666666;
  --series-1: #257de0; --series-2: #f47230; --neutral: #b9b9b6;
  --critical: #dc3c3d; --warning: #fbb315; --good: #0aac23;
}
@media (prefers-color-scheme: dark) {
  :root {
    color-scheme: dark;
    --page: #111111; --surface-1: #191919; --border: #333333; --grid: #2a2a2a;
    --text-primary: #efefef; --text-secondary: #9c9c9c;
    --series-1: #338ced; --series-2: #e76624; --neutral: #6b6b6b;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--page); color: var(--text-primary);
  font: 14px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }
main { max-width: 1120px; margin: 0 auto; padding: 28px 20px 48px; }
h1 { font-size: 22px; margin: 0 0 4px; }
h2 { font-size: 15px; margin: 0 0 2px; }
.sub { color: var(--text-secondary); margin: 0 0 20px; }
.note { color: var(--text-secondary); font-size: 12.5px; margin: 0 0 12px; }
.card { background: var(--surface-1); border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px; }
.tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 14px; }
.tile .label { color: var(--text-secondary); font-size: 12.5px; }
.tile .value { font-size: 28px; font-weight: 650; line-height: 1.2; margin-top: 4px; }
.tile .detail { color: var(--text-secondary); font-size: 12.5px; margin-top: 2px; }
.row { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-top: 14px; }
.filters { display: flex; align-items: center; gap: 10px; margin: 10px 0 6px; flex-wrap: wrap; }
select { font: inherit; color: inherit; background: var(--surface-1); border: 1px solid var(--border);
  border-radius: 6px; padding: 5px 8px; }
.legend { display: flex; gap: 16px; color: var(--text-secondary); font-size: 12.5px; margin: 4px 0 6px; flex-wrap: wrap; }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.sw { width: 14px; height: 3px; border-radius: 2px; display: inline-block; }
.sw.bar { height: 10px; width: 10px; border-radius: 3px; }
.sw.dash { background: repeating-linear-gradient(90deg, var(--series-2) 0 5px, transparent 5px 8px); }
svg { display: block; width: 100%; height: auto; overflow: visible; }
svg text { fill: var(--text-secondary); font-size: 11.5px; }
svg text.strong { fill: var(--text-primary); font-weight: 600; }
.meta { display: flex; gap: 22px; flex-wrap: wrap; font-size: 13px; margin-top: 8px; }
.meta b { font-weight: 600; }
.meta span { color: var(--text-secondary); }
#tip { position: fixed; pointer-events: none; background: var(--text-primary); color: var(--surface-1);
  padding: 7px 9px; border-radius: 6px; font-size: 12.5px; line-height: 1.4; opacity: 0;
  transition: opacity .08s; z-index: 10; max-width: 260px; white-space: nowrap; }
.brief { white-space: pre-wrap; font-size: 13.5px; }
.brief b { font-weight: 650; }
details { margin-top: 12px; }
summary { cursor: pointer; color: var(--text-secondary); font-size: 13px; }
table { border-collapse: collapse; width: 100%; margin-top: 8px; font-size: 12.5px; }
th, td { text-align: right; padding: 5px 8px; border-bottom: 1px solid var(--border); }
th:first-child, td:first-child, th.l, td.l { text-align: left; }
th { color: var(--text-secondary); font-weight: 600; }
.hit { cursor: pointer; }
@media (max-width: 820px) { .tiles { grid-template-columns: repeat(2, 1fr); } .row { grid-template-columns: 1fr; } }
</style>
</head>
<body>
<main>
  <h1>Demand forecast and inventory exceptions</h1>
  <p class="sub">Weekly run on made-up sample data: 12 outdoor and storage SKUs, 8-week forecast. Hover any chart for values.</p>

  <section class="tiles" id="tiles"></section>

  <section class="card">
    <h2>Sales history and 8-week forecast</h2>
    <div class="filters">
      <label for="sku">SKU</label>
      <select id="sku"></select>
    </div>
    <div class="legend">
      <span><i class="sw" style="background:var(--series-1)"></i>Actual units (last 52 weeks)</span>
      <span><i class="sw dash"></i>Forecast (next 8 weeks)</span>
    </div>
    <div id="lineChart"></div>
    <div class="meta" id="skuMeta"></div>
  </section>

  <div class="row">
    <section class="card">
      <h2>Forecast error by SKU</h2>
      <p class="note">Holdout WAPE on 12 weeks the tool never saw when choosing a method. Lower is better.</p>
      <div class="legend">
        <span><i class="sw bar" style="background:var(--series-1)"></i>Tool</span>
        <span><i class="sw bar" style="background:var(--neutral)"></i>Spreadsheet baseline (same week last year)</span>
      </div>
      <div id="accChart"></div>
    </section>
    <section class="card">
      <h2>Weeks of cover</h2>
      <p class="note">On-hand stock divided by forecast weekly demand. Flagged below 4 weeks or above 16.</p>
      <div id="coverChart"></div>
    </section>
  </div>

  <section class="card" style="margin-top:14px" id="briefCard">
    <h2>Planner brief, written by Claude</h2>
    <p class="note">Generated from this run's outputs through the Claude API. The tool checks every number in it against its own data.</p>
    <div class="brief" id="brief"></div>
  </section>

  <section class="card" style="margin-top:14px">
    <h2>Data table</h2>
    <details open>
      <summary>All SKUs</summary>
      <div style="overflow-x:auto"><table id="table"></table></div>
    </details>
  </section>
</main>
<div id="tip"></div>

<script>
const DATA = /*__DATA__*/null;
const S = DATA.skus;
const NS = "http://www.w3.org/2000/svg";
const tip = document.getElementById("tip");
const fmt = n => Math.round(n).toLocaleString("en-US");
const short = name => name.split(" - ")[0];
const FLAG = { "STOCKOUT RISK": { label: "\u25B2 Stockout risk", color: "var(--critical)" },
               "OVERSTOCK": { label: "\u25A0 Overstock", color: "var(--warning)" } };

function el(tag, attrs, parent, text) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (text != null) e.textContent = text;
  if (parent) parent.appendChild(e);
  return e;
}
function showTip(html, ev) {
  tip.innerHTML = html; tip.style.opacity = 1;
  const pad = 14, w = tip.offsetWidth, h = tip.offsetHeight;
  let x = ev.clientX + pad, y = ev.clientY - h - 10;
  if (x + w > window.innerWidth - 8) x = ev.clientX - w - pad;
  if (y < 8) y = ev.clientY + pad;
  tip.style.left = x + "px"; tip.style.top = y + "px";
}
function hideTip() { tip.style.opacity = 0; }
function niceMax(v) {
  const p = Math.pow(10, Math.floor(Math.log10(v))), m = v / p;
  return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * p;
}

/* ---------- tiles ---------- */
(function tiles() {
  const avg = k => S.reduce((a, s) => a + s[k], 0) / S.length;
  const tool = avg("wape"), base = avg("wapeBase");
  const better = S.filter(s => s.wape < s.wapeBase).length;
  const worse = S.filter(s => s.wape > s.wapeBase).length;
  const flagged = S.filter(s => s.flag !== "OK");
  const r = DATA.robustness;
  const items = [
    ["Forecast error (holdout WAPE)", tool.toFixed(1) + "%", "Baseline " + base.toFixed(1) + "%"],
    ["Error vs baseline", Math.round((base - tool) / base * 100) + "% lower", "Better on " + better + " SKUs, worse on " + worse],
    ["Inventory exceptions", String(flagged.length), flagged.map(s => short(s.name)).join(", ") || "None"],
    r ? ["Robustness check", r.wins + " of " + r.n, "datasets where the tool beat the baseline (" + r.tool.toFixed(1) + "% vs " + r.base.toFixed(1) + "%)"]
      : ["SKUs planned", String(S.length), DATA.horizon + "-week horizon"],
  ];
  document.getElementById("tiles").innerHTML = items.map(i =>
    '<div class="card tile"><div class="label">' + i[0] + '</div><div class="value">' + i[1] +
    '</div><div class="detail">' + i[2] + '</div></div>').join("");
})();

/* ---------- line chart ---------- */
const sel = document.getElementById("sku");
S.forEach((s, i) => { const o = document.createElement("option"); o.value = i; o.textContent = s.name; sel.appendChild(o); });

function drawLine(s) {
  const box = document.getElementById("lineChart"); box.innerHTML = "";
  const W = 1040, H = 300, m = { l: 48, r: 70, t: 14, b: 30 };
  const svg = el("svg", { viewBox: "0 0 " + W + " " + H, role: "img",
    "aria-label": "Weekly units for " + s.name + ": 52 weeks of history and an 8-week forecast" }, box);
  const n = s.history.length, h = s.forecast.length, total = n + h;
  const yMax = niceMax(Math.max(...s.history, ...s.forecast) * 1.05);
  const x = i => m.l + (W - m.l - m.r) * i / (total - 1);
  const y = v => H - m.b - (H - m.t - m.b) * v / yMax;
  for (let k = 0; k <= 4; k++) {
    const v = yMax * k / 4;
    el("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), stroke: "var(--grid)" }, svg);
    el("text", { x: m.l - 8, y: y(v) + 4, "text-anchor": "end" }, svg, fmt(v));
  }
  for (let i = n - 1; i >= 0; i -= 13) {
    const w = i - (n - 1);
    el("text", { x: x(i), y: H - 9, "text-anchor": "middle" }, svg, w === 0 ? "now" : w + " wk");
  }
  el("text", { x: x(total - 1), y: H - 9, "text-anchor": "middle" }, svg, "+" + h + " wk");
  el("line", { x1: x(n - 1), x2: x(n - 1), y1: m.t, y2: H - m.b, stroke: "var(--border)", "stroke-dasharray": "2 3" }, svg);
  const path = pts => pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join(" ");
  const hist = s.history.map((v, i) => [x(i), y(v)]);
  const fc = [[x(n - 1), y(s.history[n - 1])]].concat(s.forecast.map((v, i) => [x(n + i), y(v)]));
  el("path", { d: path(hist), fill: "none", stroke: "var(--series-1)", "stroke-width": 2, "stroke-linejoin": "round" }, svg);
  el("path", { d: path(fc), fill: "none", stroke: "var(--series-2)", "stroke-width": 2, "stroke-dasharray": "6 4", "stroke-linejoin": "round" }, svg);
  el("text", { x: fc[fc.length - 1][0] + 8, y: fc[fc.length - 1][1] + 4, class: "strong" }, svg, "Forecast");
  const cross = el("line", { y1: m.t, y2: H - m.b, stroke: "var(--text-secondary)", "stroke-width": 1, opacity: 0 }, svg);
  const dot = el("circle", { r: 4.5, stroke: "var(--surface-1)", "stroke-width": 2, opacity: 0 }, svg);
  const hit = el("rect", { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: "transparent" }, svg);
  hit.addEventListener("mousemove", ev => {
    const r = svg.getBoundingClientRect();
    const px = (ev.clientX - r.left) / r.width * W;
    const i = Math.max(0, Math.min(total - 1, Math.round((px - m.l) / (W - m.l - m.r) * (total - 1))));
    const isF = i >= n, v = isF ? s.forecast[i - n] : s.history[i];
    cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("opacity", 0.5);
    dot.setAttribute("cx", x(i)); dot.setAttribute("cy", y(v)); dot.setAttribute("opacity", 1);
    dot.setAttribute("fill", isF ? "var(--series-2)" : "var(--series-1)");
    const w = i - (n - 1);
    showTip((isF ? "Forecast, week +" + w : (w === 0 ? "Latest week" : Math.abs(w) + " weeks ago")) + "<br><b>" + fmt(v) + " units</b>", ev);
  });
  hit.addEventListener("mouseleave", () => { cross.setAttribute("opacity", 0); dot.setAttribute("opacity", 0); hideTip(); });

  const f = FLAG[s.flag];
  document.getElementById("skuMeta").innerHTML =
    "<div><span>Method chosen</span> <b>" + s.method.replace(/_/g, " ") + "</b></div>" +
    "<div><span>Holdout WAPE</span> <b>" + s.wape.toFixed(1) + "%</b> <span>vs baseline " + s.wapeBase.toFixed(1) + "%</span></div>" +
    "<div><span>Bias</span> <b>" + (s.bias > 0 ? "+" : "") + s.bias.toFixed(1) + "%</b></div>" +
    "<div><span>On hand</span> <b>" + fmt(s.onHand) + "</b> <span>units, " + s.cover.toFixed(1) + " weeks of cover</span></div>" +
    "<div><b>" + (f ? f.label : "\u2713 Cover OK") + "</b></div>";
}
sel.addEventListener("change", () => drawLine(S[+sel.value]));
function pick(i) { sel.value = i; drawLine(S[i]); document.getElementById("lineChart").scrollIntoView({ behavior: "smooth", block: "center" }); }

/* ---------- accuracy bars ---------- */
(function acc() {
  const box = document.getElementById("accChart");
  const W = 500, rowH = 30, m = { l: 150, r: 16, t: 4, b: 24 }, H = m.t + m.b + rowH * S.length;
  const svg = el("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": "Holdout forecast error per SKU, tool versus baseline" }, box);
  const xMax = niceMax(Math.max(...S.map(s => Math.max(s.wape, s.wapeBase))));
  const x = v => m.l + (W - m.l - m.r) * v / xMax;
  for (let k = 0; k <= 4; k++) {
    const v = xMax * k / 4;
    el("line", { x1: x(v), x2: x(v), y1: m.t, y2: H - m.b, stroke: "var(--grid)" }, svg);
    el("text", { x: x(v), y: H - 7, "text-anchor": "middle" }, svg, v + "%");
  }
  S.forEach((s, i) => {
    const y0 = m.t + rowH * i;
    el("text", { x: m.l - 8, y: y0 + rowH / 2 + 4, "text-anchor": "end" }, svg, short(s.name));
    const bar = (v, dy, fill) => el("path", { d: "M" + m.l + " " + (y0 + dy) + "H" + (x(v) - 4) + "a4 4 0 0 1 4 4v1a4 4 0 0 1 -4 4H" + m.l + "Z", fill: fill }, svg);
    bar(s.wape, 5, "var(--series-1)"); bar(s.wapeBase, 16, "var(--neutral)");
    const hit = el("rect", { x: 0, y: y0, width: W, height: rowH, fill: "transparent", class: "hit" }, svg);
    hit.addEventListener("mousemove", ev => showTip("<b>" + s.name + "</b><br>Tool " + s.wape.toFixed(1) + "%<br>Baseline " + s.wapeBase.toFixed(1) + "%<br>" +
      (s.wape < s.wapeBase ? "Tool is better" : s.wape > s.wapeBase ? "Baseline is better" : "Same") + "<br>Click to chart this SKU", ev));
    hit.addEventListener("mouseleave", hideTip);
    hit.addEventListener("click", () => pick(i));
  });
})();

/* ---------- cover bars ---------- */
(function cover() {
  const box = document.getElementById("coverChart");
  const W = 500, rowH = 30, m = { l: 150, r: 16, t: 20, b: 24 }, H = m.t + m.b + rowH * S.length;
  const svg = el("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": "Weeks of cover per SKU with stockout and overstock thresholds" }, box);
  const xMax = Math.max(20, niceMax(Math.max(...S.map(s => s.cover))));
  const x = v => m.l + (W - m.l - m.r) * v / xMax;
  for (let v = 0; v <= xMax; v += 4) {
    el("line", { x1: x(v), x2: x(v), y1: m.t, y2: H - m.b, stroke: "var(--grid)" }, svg);
    el("text", { x: x(v), y: H - 7, "text-anchor": "middle" }, svg, v);
  }
  [[DATA.stockoutBelow, "4 wk minimum"], [DATA.overstockAbove, "16 wk maximum"]].forEach(t => {
    el("line", { x1: x(t[0]), x2: x(t[0]), y1: m.t - 4, y2: H - m.b, stroke: "var(--text-secondary)", "stroke-dasharray": "3 3" }, svg);
    el("text", { x: x(t[0]), y: 10, "text-anchor": t[0] > 10 ? "end" : "start", dx: t[0] > 10 ? -4 : 4 }, svg, t[1]);
  });
  S.forEach((s, i) => {
    const y0 = m.t + rowH * i, f = FLAG[s.flag];
    el("text", { x: m.l - 8, y: y0 + rowH / 2 + 4, "text-anchor": "end", class: f ? "strong" : "" }, svg, short(s.name));
    const xe = x(Math.min(s.cover, xMax));
    el("path", { d: "M" + m.l + " " + (y0 + 9) + "H" + (xe - 4) + "a4 4 0 0 1 4 4v4a4 4 0 0 1 -4 4H" + m.l + "Z", fill: f ? f.color : "var(--series-1)" }, svg);
    if (f) {
      const inside = xe > W - 130;
      el("text", { x: inside ? xe - 8 : xe + 8, y: y0 + rowH / 2 + 4, "text-anchor": inside ? "end" : "start", class: "strong",
        style: inside ? "fill:#191919" : "" }, svg, f.label + " (" + s.cover.toFixed(1) + ")");
    }
    const hit = el("rect", { x: 0, y: y0, width: W, height: rowH, fill: "transparent", class: "hit" }, svg);
    hit.addEventListener("mousemove", ev => showTip("<b>" + s.name + "</b><br>" + s.cover.toFixed(1) + " weeks of cover<br>On hand " + fmt(s.onHand) +
      " units<br>8-week forecast " + fmt(s.need8) + " units<br>" + (f ? f.label : "Within range") + "<br>Click to chart this SKU", ev));
    hit.addEventListener("mouseleave", hideTip);
    hit.addEventListener("click", () => pick(i));
  });
})();

/* ---------- brief + table ---------- */
(function brief() {
  if (!DATA.brief) { document.getElementById("briefCard").style.display = "none"; return; }
  const esc = t => t.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  const lines = DATA.brief.split("\n").filter(l => !/^#\s/.test(l) && l.trim() !== "---");
  document.getElementById("brief").innerHTML = esc(lines.join("\n").trim())
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\*(.+?)\*/g, "<i>$1</i>").replace(/\n{3,}/g, "\n\n");
})();
(function table() {
  const head = ["SKU", "Method", "Tool WAPE", "Baseline WAPE", "Bias", "On hand", "8-wk forecast", "Weeks of cover", "Status"];
  document.getElementById("table").innerHTML = "<tr>" + head.map((h, i) => "<th" + (i === 1 || i === 8 ? ' class="l"' : "") + ">" + h + "</th>").join("") + "</tr>" +
    S.map(s => "<tr><td>" + s.name + '</td><td class="l">' + s.method.replace(/_/g, " ") + "</td><td>" + s.wape.toFixed(1) + "%</td><td>" + s.wapeBase.toFixed(1) +
      "%</td><td>" + (s.bias > 0 ? "+" : "") + s.bias.toFixed(1) + "%</td><td>" + fmt(s.onHand) + "</td><td>" + fmt(s.need8) + "</td><td>" + s.cover.toFixed(1) +
      '</td><td class="l">' + (FLAG[s.flag] ? FLAG[s.flag].label : "OK") + "</td></tr>").join("");
})();

const first = S.findIndex(s => s.flag === "STOCKOUT RISK");
sel.value = first < 0 ? 0 : first; drawLine(S[+sel.value]);
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
