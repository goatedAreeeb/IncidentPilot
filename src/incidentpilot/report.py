"""Offline evidence inspector. All untrusted strings are escaped before rendering."""

from dataclasses import asdict
from html import escape
from string import Template

from incidentpilot.agent.graph import Report
from incidentpilot.approval.policy import propose
from incidentpilot.config import DEPENDENCIES, ROOT, SCHEMA, WINDOW, WINDOWS
from incidentpilot.detection.baseline import CONFIG_ID, Window, threshold, windows
from incidentpilot.ingest.schema import Event, Kind
from incidentpilot.retrieval.hybrid import CORPUS_ID
from incidentpilot.storage import canonical, publish


def clock(tick: int) -> str:
    minutes, seconds = divmod(int(tick * WINDOW.total_seconds()), 60)
    return f"{minutes:02}:{seconds:02}"


def _table(headers: list[str], rows: list[str]) -> str:
    head = "".join(f'<th scope="col">{h}</th>' for h in headers)
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def _timeline(rows: list[Window], flagged: set[tuple[str, int]]) -> tuple[str, str]:
    peak = max((r.mean_ms for r in rows if r.service == "api"), default=0) or 1
    bars, panels = [], []
    for i in range(WINDOWS):
        group = [r for r in rows if r.tick == i]
        value = next(r.mean_ms for r in group if r.service == "api")
        alarm = ("api", i) in flagged
        status = "alert" if alarm else "no alert"
        description = f"{clock(i)} · {value:.1f} ms · {status}"
        bars.append(
            f'<a href="#w{i}" class="bar {"alert" if alarm else ""}" title="{description}" aria-label="{description}"><span style="height:{value / peak * 100:.2f}%"></span></a>'
        )
        lines = [
            f"<tr><td>{escape(r.service)}</td><td>{r.mean_ms:.1f}</td><td>{r.peak_ms:.0f}</td><td>{r.error_rate:.0%}</td><td>{'Alert' if (r.service, i) in flagged else 'Clear'}</td></tr>"
            for r in group
        ]
        table = _table(["Service", "Mean ms", "Peak ms", "Errors", "Signal"], lines)
        panels.append(
            f'<div class="panel" id="w{i}" tabindex="-1"><div class="row"><b>{clock(i)} – {clock(i + 1)}</b><a href="#timeline">Close details</a></div>{table}</div>'
        )
    return "".join(bars), "".join(panels)


def _findings(report: Report) -> tuple[str, str]:
    entries = {e.id: e for e in report.evidence}
    ranking = []
    for i, h in enumerate(report.hypotheses, 1):
        refs = []
        for key in (*h.evidence_ids, *h.conflicting_ids):
            item = entries[key]
            label = (
                "Successful request"
                if key in h.conflicting_ids
                else f"{item.service_id} {item.kind}"
            )
            refs.append(f'<a href="#e{escape(key)}">{escape(label)}</a>')
        ranking.append(
            f'<div class="rank"><div class="row"><h3>{i}. {escape(h.service.title())} · {escape(h.code.replace("_", " "))}</h3><b class="score">{h.score:.2f}</b></div><p>{escape(h.rationale)}</p><div class="refs">{"".join(refs)}</div></div>'
        )
    if not ranking:
        return "<p>No verified service hypothesis.</p>", "<p>No supporting records cited.</p>"
    lines = []
    for e in report.evidence:
        unit = " ms" if e.kind == Kind.METRIC else ""
        lines.append(
            f'<tr id="e{escape(e.id)}" tabindex="-1"><td><time>{e.timestamp:%H:%M:%S}</time></td><td>{escape(e.source)}</td><td>{escape(e.kind)}</td><td>{escape(str(e.value))}{unit}</td><td><code>{escape(e.id)}<br>{escape(e.trace_id)}</code></td></tr>'
        )
    return "".join(ranking), _table(["Time", "Source", "Kind", "Value", "Event / trace ID"], lines)


def render(report: Report, rows: list[Window]) -> str:
    flagged = {(r.service, r.tick) for r in threshold(rows)}
    bars, panels = _timeline(rows, flagged)
    ranking, evidence = _findings(report)
    lead = report.hypotheses[0] if report.hypotheses else None
    title = f"Suspected {lead.service} issue" if lead else "Cause undetermined"
    if report.reason == "no_sustained_alert":
        title = "No sustained alert"
    subtitle = {
        "complete": "Review the cited records before acting. Other causes remain possible.",
        "abstained": "The available signals do not support a root cause.",
        "partial": "Investigation incomplete. "
        + report.reason.replace("_", " ").capitalize()
        + ".",
    }[report.status]
    api = [r for r in rows if r.service == "api"]
    affected = {service for service, _ in flagged}
    stats = [
        ("First alert", clock(report.alerts[0].start) if report.alerts else "None"),
        ("Alerting services", f"{len(affected)} / {len(DEPENDENCIES)}"),
        ("Peak API request", f"{max(r.peak_ms for r in api):.0f} ms"),
        ("Cited records", str(len(report.evidence))),
    ]
    passage = "<p>No verified diagnostic passage available.</p>"
    if report.runbooks:
        p = report.runbooks[0]
        passage = f"<h3>{escape(p.title)}</h3><p>{escape(p.passage)}</p><details><summary>{escape(p.id)} · v{p.version} · Search scores</summary><small>BM25 {p.bm25:.3f} · Cosine {p.cosine:.3f} · Fusion {p.fused:.5f}</small><br><code>{escape(p.sha256)}</code></details>"
    routes = []
    for leaf in DEPENDENCIES["api"]:
        nodes = [
            f'<b class="{"hit" if s in affected else ""}">{escape(s)}</b>'
            for s in ("frontend", "api", leaf)
        ]
        routes.append(f'<div class="route">{" → ".join(nodes)}</div>')
    audit = (
        _table(
            ["Step", "Tool", "Service", "Outcome"],
            [
                f"<tr><td>{i}</td><td>{escape(a.tool)}</td><td>{escape(a.service)}</td><td>{escape(a.state)}</td></tr>"
                for i, a in enumerate(report.audit, 1)
            ],
        )
        if report.audit
        else "<p>No tools were called.</p>"
    )
    template = Template((ROOT / "web/report.html").read_text(encoding="utf8"))
    return template.substitute(
        title=escape(title),
        short=escape(report.investigation_id[:8]),
        status=report.status.capitalize(),
        tone="warn" if report.status == "partial" else "",
        subtitle=escape(subtitle),
        stats="".join(
            f'<article><span class="label">{k}</span><strong class="number">{v}</strong></article>'
            for k, v in stats
        ),
        bars=bars,
        panels=panels,
        ranking=ranking,
        evidence=evidence,
        passage=passage,
        routes="".join(routes),
        audit=audit,
        run=escape(report.run_id),
        investigation=escape(report.investigation_id),
    )


def verified_payload(
    report: Report, events: tuple[Event, ...], *, scope: str = ""
) -> dict[str, object]:
    """Validate citations before either CLI publication or API serialization."""
    if not events or events[0].run_id != report.run_id:
        raise ValueError("report does not belong to this run")
    known = {e.id: e for e in events}
    if any(known.get(e.id) != e or e.run_id != report.run_id for e in report.evidence):
        raise ValueError("evidence mismatch")
    cited = {key for h in report.hypotheses for key in h.evidence_ids + h.conflicting_ids}
    if cited != {e.id for e in report.evidence}:
        raise ValueError("unresolved citation")
    payload = asdict(report)
    action = propose(report, scope=scope)
    proposal = asdict(action) if action else None
    payload.update(
        proposal=proposal,
        schema=SCHEMA,
        policy="triage-v1",
        detector=CONFIG_ID,
        corpus=CORPUS_ID,
        uncertainty="Heuristic scores. No calibrated probability.",
        evidence=[e.record() for e in report.evidence],
    )
    return payload


def export(report: Report, events: tuple[Event, ...]) -> dict[str, object]:
    payload = verified_payload(report, events)
    document = render(report, windows(events))
    key = report.investigation_id
    data = publish(f"{key}.report.json", canonical(payload))
    page = publish(f"{key}.html", document)
    return {
        "run_id": report.run_id,
        "status": report.status,
        "reason": report.reason,
        "lead": report.hypotheses[0].service if report.hypotheses else None,
        "report": str(data),
        "proposal": payload["proposal"],
        "dashboard": str(page),
    }
