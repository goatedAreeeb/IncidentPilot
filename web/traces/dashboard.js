"use strict";
const get = id => document.getElementById(id);
const {cases, manifest, detection} = JSON.parse(get("capture").textContent);
const statusNames = {healthy:"Healthy", review:"Needs review", partial:"Incomplete"};
const spanNames = ["Checkout", "HTTP client", "Catalog", "Inventory read"];
const duration = span => (span.end_ns - span.start_ns) / 1e6;
const ms = value => value.toFixed(2) + " ms";

function put(parent, type, text, style) {
  const el = document.createElement(type);
  if (style) el.className = style;
  if (text != null) el.textContent = text;
  parent.append(el);
  return el;
}

function waterfall(spans) {
  const chart = get("chart");
  if (!spans.length) {
    put(chart, "p", "No linked service spans. This control uses a new trace ID.");
    return;
  }
  const total = duration(spans[0]);
  spans.forEach((span, depth) => {
    const row = put(chart, "div", null, "track");
    put(row, "span", spanNames[depth]);
    const offset = (span.start_ns - spans[0].start_ns) / 1e6;
    const lane = put(row, "div", null, "lane");
    const bar = put(lane, "span");
    bar.style.left = 100 * offset / total + "%";
    bar.style.width = 100 * duration(span) / total + "%";
    bar.title = "Start +" + ms(offset) + " · " + span.id;
    put(row, "small", ms(duration(span)));
  });
}

function select(i) {
  const item = cases[i];
  const {event, procedure, guide, draft, waits, alarms, spans, status} = item;
  for (const id of ["chart","findings","sources","draft","history","timing"]) get(id).replaceChildren();
  [...get("list").children].forEach((btn, index) => btn.setAttribute("aria-pressed", String(index === i)));
  get("title").textContent = item.title;
  get("outcome").textContent = statusNames[status];
  get("outcome").className = "badge " + status;
  const request = spans.length ? "HTTP " + (event?.http_status ?? 504) : "Withheld trace";
  get("meta").textContent = request + (event ? " · SQLSTATE " + event.code : " · No catalog reply")
    + (spans.length ? " · " + ms(duration(spans[0])) : "");
  if (item.investigation_ms != null) {
    const timing = get("timing");
    put(timing, "span", "Investigation after capture");
    const seconds = item.investigation_ms / 1000;
    put(timing, "strong", seconds < 1 ? item.investigation_ms + " ms" : seconds.toFixed(2) + " s");
  }
  waterfall(spans);
  const findings = get("findings");
  if (procedure) put(findings, "p", procedure.fact);
  else if (status === "healthy") put(findings, "p", "The inventory read succeeded. No model call was needed.");
  else put(findings, "p", "No matching wait samples. The agent stopped before choosing a cause.");
  if (waits) put(findings, "p", "PostgreSQL samples · " + waits.blocked + " blocked · "
    + waits.sleeping + " sleeping · " + waits.other + " other. Model choice · " + item.choice);
  if (spans.length === 4) {
    const fraction = duration(spans[3]) / duration(spans[0]);
    put(findings, "p", "The query occupied " + (100 * fraction).toFixed(1) + "% of checkout time. "
      + (alarms.length ? "Alerts from " + alarms.join(", ") + "." : "No latency alerts."));
  } else put(findings, "p", "Latency detectors skipped this incomplete trace.");
  if (procedure) {
    const sources = get("sources");
    put(sources, "h3", "Suggested checks");
    put(sources, "strong", procedure.title);
    put(sources, "p", procedure.check);
    put(sources, "small", "trace-" + procedure.code + " · v1 · hybrid rank " + procedure.rank);
    if (guide) {
      put(sources, "strong", guide.title);
      put(sources, "p", guide.check);
      put(sources, "small", guide.id + " · v" + guide.version + " · database rank " + item.guide_rank);
      if (item.retrieval_route === "required_read") {
        put(sources, "p", "The first answer skipped retrieval. The workflow discarded it and required a guide lookup.", "fallback");
      }
    }
  }
  if (draft) {
    put(get("draft"), "h3", "Unverified model draft");
    put(get("draft"), "p", draft);
  }
  const history = get("history");
  put(history, "p", "Trace · " + item.trace);
  for (const span of spans) put(history, "p", span.name + " · " + span.id + " · parent " + (span.parent ?? "root"));
  put(history, "p", "Agent · " + (item.audit.join(" → ") || "No calls"));
  if (procedure) put(history, "p", "Trace retrieval · " + Object.entries(procedure.scores)
    .map(([id, score]) => id + " " + score.toFixed(6)).join(" / "));
}

const paired = cases.filter(c => c.waits);
for (const item of paired) {
  const card = put(get("contrast"), "div", null, "pair");
  put(card, "strong", item.title);
  put(card, "small", "Inventory read · " + item.event.elapsed_ms + " ms");
  const {blocked, sleeping, other} = item.waits;
  put(card, "span", blocked + " blocked · " + sleeping + " sleeping · " + other + " other");
  put(card, "b", "Wait rule " + item.rule + " · Qwen " + item.choice);
}
const matches = paired.filter(c => c.rule === c.choice).length;
get("takeaway").textContent = "Qwen matched the rule on " + matches + " of " + paired.length
  + " decisions. These cases show no advantage over the rule. The draft still needs review.";
get("count").textContent = cases.length + " recorded";
cases.forEach((item, i) => {
  const btn = put(get("list"), "button", item.title, item.status);
  btn.setAttribute("aria-controls","case");
  put(btn, "small", item.spans.length ? "HTTP " + (item.event?.http_status ?? 504) + " · "
    + ms(duration(item.spans[0])) : "No linked spans");
  btn.addEventListener("click", () => select(i));
});
select(2);
get("split").textContent = manifest.train + " healthy requests for calibration. "
  + manifest.test + " complete traces for scoring, including 3 injected faults. Two incomplete controls excluded.";
for (const [name, result] of Object.entries(detection.methods)) {
  const row = put(get("metrics"), "tr");
  put(row, "th", name).scope = "row";
  put(row, "td", result.tp + " / " + (result.tp + result.fn));
  put(row, "td", String(result.fn));
  put(row, "td", result.fp + " / " + (result.fp + result.tn));
}
get("limits").textContent = "Nearest-neighbor cutoff · " + ms(detection.knn_limit_ms)
  + ". One controlled run on a single host. These results do not estimate production accuracy.";
for (const [key, value] of Object.entries(manifest)) put(get("manifest"), "p", key + " · " + value);
