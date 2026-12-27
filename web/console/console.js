import {ConsoleClient, timeAt} from "./client.mjs";

const $ = id => document.getElementById(id);
const say = text => { $("progress").textContent = text; };
const stored = "incidentpilot.console.v1";
const saved = restore();
const client = new ConsoleClient(saved.token);
const history = saved.history || [];
let selected;
let current;
let control;
let deciding = false;
let service = "api";
let tick = 0;
let evidenceRequest = 0;

function node(tag, text, cls) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}

function list(entries) {
  const dl = node("dl");
  for (const [key, value] of entries) dl.append(node("dt", key), node("dd", value));
  return dl;
}

function badge(text, warn = false) {
  return node("span", text, warn ? "badge warn" : "badge");
}

const names = {api: "API", database: "Database", frontend: "Frontend", upstream: "Upstream", cache: "Cache"};
const title = key => names[key] || key;
const human = key => key.replaceAll("_", " ");
const when = index => timeAt(index, current.run.window_seconds);

function restore() {
  try {
    const value = JSON.parse(sessionStorage.getItem(stored));
    const id = s => typeof s === "string" && /^[a-f0-9]{32}$/.test(s);
    if (value && typeof value.token === "string" && /^[\w-]{43}$/.test(value.token) &&
        Array.isArray(value.history) && value.history.length <= 8 &&
        value.history.every(item => item && id(item.runId) && (!item.jobId || id(item.jobId)) &&
          typeof item.label === "string" && Number.isInteger(item.steps))) return value;
  } catch { /* An unavailable or damaged store must not block a fresh session. */ }
  return {};
}

function save() {
  try {
    if (client.token) {
      sessionStorage.setItem(stored, JSON.stringify({
        token: client.token, history, selectedRun: selected?.runId
      }));
    } else sessionStorage.removeItem(stored);
  } catch {
    $("storageNotice").hidden = false;
  }
}

function reset() {
  history.length = 0;
  client.token = null;
  save();
  evidenceRequest++;
  selected = current = null;
  for (const id of ["end", "decision", "source"]) $(id).close();
  for (const id of ["record", "scope", "versions", "proposal", "ranks", "runbook", "audit",
      "bars", "map", "reason", "lead", "clock", "mean", "signal", "errors", "outcome",
      "count", "onset", "affected", "peak", "decisionError"]) $(id).replaceChildren();
  $("history").replaceChildren(new Option("No saved runs"));
  $("result").hidden = $("download").hidden = $("error").hidden = true;
  busy(false);
  say("Session ended. Start a new session for another replay.");
  $("reset").textContent = "New session";
  $("reset").onclick = () => location.reload();
  $("reset").focus();
}

function showError(error) {
  $("error").hidden = false;
  $("error").textContent = error.message;
  if (error.status === 401) {
    reset();
    say("Session expired. Start a new session to replay again.");
  }
}

function busy(value) {
  for (const id of ["submit", "seed", "scenario", "steps"]) $(id).disabled = value || !client.token;
  $("history").disabled = value || !history.length || !client.token;
  $("reset").disabled = value;
  $("stop").hidden = !value || !control;
}

function selectTime(next) {
  tick = next;
  const atTick = current.run.timeline.filter(row => row.tick === tick);
  const point = atTick.find(row => row.service === service);
  $("clock").textContent = when(tick) + " – " + when(tick + 1);
  $("mean").textContent = point.mean_ms.toFixed(1) + " ms";
  $("errors").textContent = Math.round(point.error_rate * 100) + "% errors";
  $("signal").replaceChildren(badge(point.alert ? "Alert" : "Clear", point.alert));
  for (const [i, button] of Array.from($("bars").children).entries()) {
    button.setAttribute("aria-pressed", String(i === tick));
    button.tabIndex = i === tick ? 0 : -1;
  }
  for (const button of $("map").children) {
    const row = atTick.find(x => x.service === button.dataset.service);
    button.classList.toggle("alert", row.alert);
    button.setAttribute("aria-pressed", String(row.service === service));
    button.setAttribute("aria-label", [title(row.service), row.mean_ms + " ms", row.alert ? "alert" : "clear"].join(", "));
    button.lastElementChild.textContent = row.mean_ms.toFixed(1) + " ms";
  }
}

function plot() {
  const series = current.run.timeline.filter(r => r.service === service);
  const peak = Math.max(1, ...series.map(r => r.mean_ms));
  $("latency").textContent = title(service) + " · Mean latency";
  $("bars").replaceChildren();
  for (const row of series) {
    const bar = node("button", undefined, row.alert ? "bar alert" : "bar");
    const height = Math.max(1, row.mean_ms * 100 / peak);
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 12 100");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("aria-hidden", "true");
    const rect = document.createElementNS(svg.namespaceURI, "rect");
    rect.setAttribute("width", "12");
    rect.setAttribute("height", height);
    rect.setAttribute("y", 100 - height);
    rect.setAttribute("rx", "2");
    svg.append(rect);
    bar.append(svg);
    bar.title = when(row.tick) + " · " + row.mean_ms.toFixed(1) + " ms · " + (row.alert ? "Alert" : "Clear");
    bar.setAttribute("aria-label", bar.title);
    bar.onclick = () => selectTime(row.tick);
    bar.onkeydown = event => {
      const moves = {ArrowRight: tick+1, ArrowLeft: tick-1, Home: 0, End: series.length-1};
      if (!Object.hasOwn(moves, event.key)) return;
      event.preventDefault();
      selectTime(Math.max(0, Math.min(series.length-1, moves[event.key])));
      $("bars").children[tick].focus();
    };
    $("bars").append(bar);
  }
  selectTime(tick);
}

async function inspect(id) {
  const request = ++evidenceRequest;
  $("record").textContent = "Resolving citation…";
  $("source").showModal();
  try {
    const data = await client.evidence(current.job.job_id, id);
    if (request !== evidenceRequest) return;
    const related = current.job.report.evidence.filter(e => e.trace_id === data.trace_id);
    $("record").replaceChildren(list([
      ["Service", title(data.service_id)], ["Source", data.source], ["Time", data.timestamp],
      ["Kind", data.kind], ...Object.entries(data.payload), ["Event ID", data.id],
      ["Trace ID", data.trace_id], ["Replay ID", data.run_id], ["Schema", data.schema]
    ]), node("h3", "Cited records on this trace"));
    for (const e of related) {
      $("record").append(node("p", title(e.service_id) + " · " + e.kind + " · " + Object.values(e.payload).join(", ")));
    }
  } catch (error) {
    if (request !== evidenceRequest) return;
    if (error.status === 401) showError(error);
    else $("record").textContent = error.message;
  }
}

function findings(report) {
  $("ranks").replaceChildren();
  $("runbook").replaceChildren();
  $("audit").replaceChildren();
  const indexed = new Map(report?.evidence.map(e => [e.id, e]));
  for (const [rank, h] of (report?.hypotheses || []).entries()) {
    const card = node("article", undefined, "hypothesis");
    const heading = node("div", undefined, "row");
    heading.append(node("h3", (rank+1) + ". " + title(h.service) + " · " + human(h.code)),
      node("span", h.score.toFixed(2), "score"));
    const refs = node("div", undefined, "refs");
    for (const key of [...h.evidence_ids, ...h.conflicting_ids]) {
      const event = indexed.get(key);
      const contrary = h.conflicting_ids.includes(key);
      const label = contrary ? "Successful request" : title(event.service_id) + " " + event.kind;
      const link = node("button", label + " ↗", contrary ? "counter" : "");
      link.onclick = () => inspect(key);
      refs.append(link);
    }
    card.append(heading, node("p", h.rationale), refs);
    $("ranks").append(card);
  }
  if (!$("ranks").childElementCount) $("ranks").append(node("p", "No verified service hypothesis."));
  const book = report?.runbooks[0];
  if (book) {
    const details = node("details");
    details.append(node("summary", book.id + " · v" + book.version + " · Retrieval scores"),
      list([["BM25",book.bm25.toFixed(4)],["Cosine",book.cosine.toFixed(4)],
        ["RRF",book.fused.toFixed(5)],["SHA-256",book.sha256]]));
    $("runbook").append(node("h3", book.title), node("p", book.passage), details);
  } else $("runbook").append(node("p", "No verified runbook passage for this result."));
  const calls = report?.audit || [];
  $("count").textContent = calls.length + (calls.length === 1 ? " call / " : " calls / ") + selected.steps + " allowed";
  calls.forEach((call,i) => {
    const row = node("div", undefined, "row");
    row.append(node("span", (i+1) + ". " + human(call.tool)), node("span",title(call.service)),
      badge(human(call.state),call.state !== "ok"));
    $("audit").append(row);
  });
  if (!calls.length) $("audit").append(node("p","No diagnostic tools were called."));
  const ids = [["Replay",current.run.replay_id],["Request",current.run.run_id]];
  if (report) ids.push(["Investigation",report.investigation_id],["Policy",report.policy],
    ["Telemetry",report.schema],["Detector",report.detector],["Runbooks",report.corpus]);
  $("versions").replaceChildren(...list(ids).children);
}

function review() {
  const proposal = current.job?.report.proposal;
  const receipt = current.job?.receipt;
  $("review").hidden = !proposal || Boolean(receipt);
  $("proposal").replaceChildren();
  if (!proposal) {
    $("proposal").append(node("p","A complete diagnosis is required for simulation."));
    return;
  }
  const scope = title(proposal.service) + " · " + when(proposal.tick) + " – " + when(proposal.tick+1);
  $("scope").textContent = scope + " · " + proposal.action_id;
  $("proposal").append(node("p", "Open circuit · " + scope));
  if (!receipt) return;
  const sim = receipt.simulation;
  $("proposal").append(node("h3", sim ? "Simulation approved" : "Simulation declined"));
  if (sim) $("proposal").append(node("p", sim.failed_calls_avoided + " failed calls avoided · " +
    sim.successful_calls_lost + " successful calls lost"));
  $("proposal").append(list([["Action ID",receipt.action_id],["Recorded",receipt.decided_at]]));
}

function render(data, item) {
  selected = item;
  current = data;
  const {run, job} = current;
  const report = job?.report;
  const lead = report?.hypotheses[0];
  const partial = report?.status === "partial";
  // The inputs must describe the result on screen, including after a reload.
  if (item.scenario) $("scenario").value = item.scenario;
  if (item.seed !== undefined) $("seed").value = item.seed;
  $("steps").value = item.steps;
  const api = run.timeline.filter(r => r.service === "api");
  document.querySelector(".summary").classList.toggle("flagged", Boolean(run.incident));
  $("outcome").textContent = partial ? "Partial investigation" : run.incident ? "Investigation · " + report.status : "No incident detected";
  $("lead").textContent = lead ? "Suspected " + lead.service + " issue" : run.incident ? "Cause undetermined" : "No sustained alert";
  $("reason").textContent = partial ? "Investigation stopped · " + human(report.reason) :
    lead ? "Review the supporting records and successful requests." : "Signals do not support a root cause.";
  $("onset").textContent = run.incident ? when(run.incident.opened_tick) : "None";
  $("affected").textContent = (run.incident?.affected_services.length || 0) + " / " + Object.keys(run.dependencies).length;
  $("peak").textContent = Math.max(...api.map(row => row.peak_ms)) + " ms";
  $("map").replaceChildren();
  service = "api";
  tick = run.incident?.opened_tick ?? api.reduce((a,b) => a.mean_ms > b.mean_ms ? a : b).tick;
  for (const name of ["frontend", ...run.dependencies.frontend, ...run.dependencies.api]) {
    const button = node("button", title(name), "node");
    button.append(node("span"));
    button.dataset.service = name;
    button.onclick = () => { service = name; plot(); };
    $("map").append(button);
  }
  plot();
  findings(report);
  review();
  $("history").replaceChildren(...history.map((entry,i) => new Option(
    entry.label + " · " + entry.steps + (entry.steps === 1 ? " step" : " steps"), String(i)
  )));
  $("history").value = String(history.indexOf(item));
  save();
  $("result").hidden = false;
  $("download").hidden = false;
  say(item.label + " · " + (report?.status || "no incident") + " · " + item.steps + " steps allowed");
}

async function execute(item = null) {
  $("result").hidden = $("download").hidden = $("error").hidden = true;
  control = item ? null : {
    cancelled: false, investigating: false,
    progress(state) { say((this.investigating ? "Investigation" : "Replay") + " · " + state); }
  };
  busy(true);
  try {
    if (item) {
      say("Loading replay…");
      render(await client.load(item), item);
    } else {
      const scenario = $("scenario").value;
      const seed = $("seed").valueAsNumber;
      const steps = $("steps").valueAsNumber;
      const data = await client.replay({scenario, seed, steps}, control);
      const record = {
        label: $("scenario").selectedOptions[0].text + " · " + seed,
        runId: data.run.run_id, jobId: data.job?.job_id, steps, scenario, seed
      };
      history.unshift(record);
      render(data, record);
    }
  } catch (error) {
    say("Investigation unavailable");
    showError(error);
    $("history").selectedIndex = -1;
  } finally {
    control = null;
    busy(false);
  }
}

async function decide(decision) {
  if (deciding) return;
  deciding = true;
  for (const b of $("decision").querySelectorAll("button")) b.disabled = true;
  $("decisionError").textContent = "";
  try {
    current.job.receipt = await client.decide(current.job, decision);
    review();
    $("decision").close();
    $("proposal").focus();
    say("Decision recorded · " + selected.label);
  } catch (error) {
    if (error.status === 401) showError(error);
    else $("decisionError").textContent = error.message + " Reload to check the recorded decision.";
  } finally {
    deciding = false;
    for (const b of $("decision").querySelectorAll("button")) b.disabled = false;
  }
}

$("replay").onsubmit = event => { event.preventDefault(); execute(); };
$("stop").onclick = () => { if (control) { control.cancelled = true; say("Cancelling…"); } };
$("history").onchange = () => execute(history[$("history").selectedIndex]);
$("review").onclick = () => { $("decisionError").textContent = ""; $("decision").showModal(); };
$("decision").oncancel = event => { if (deciding) event.preventDefault(); };
$("approve").onclick = () => decide("approve");
$("decline").onclick = () => decide("decline");
$("reset").onclick = () => $("end").showModal();
$("confirmEnd").onclick = async () => {
  try { await client.end(); }
  catch (error) { if (error.status !== 401) { $("end").close(); showError(error); return; } }
  reset();
};
for (const button of document.querySelectorAll("[data-close]")) {
  button.onclick = () => $(button.dataset.close).close();
}
$("download").onclick = () => {
  const anchor = node("a");
  anchor.href = URL.createObjectURL(new Blob([JSON.stringify(current, null, 2)], {type:"application/json"}));
  anchor.download = current.run.replay_id + ".investigation.json";
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(anchor.href), 1000);
};

async function boot() {
  busy(true);
  try {
    const health = await client.request("/ready");
    $("health").textContent = "Local API · " + health.version;
    $("health").classList.add("ok");
    if (!client.token) {
      await client.start();
      save();
    }
    const previous = history.find(entry => entry.runId === saved.selectedRun);
    await execute(previous || history[0] || null);
  } catch (error) {
    $("health").textContent = "Local API unavailable";
    say("Check the server and reload.");
    showError(error);
    busy(false);
  }
}
boot();
