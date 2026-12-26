// One tab owns one bearer token. Only resource ids go into session history.
export class RequestError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

export class ConsoleClient {
  constructor(token = null, transport = (path, options) => fetch(path, options)) {
    this.token = token;
    this.transport = transport;
  }

  async request(path, method = "GET", body, key) {
    if (!/^\/(v1\/|ready$|health$)/.test(path)) throw new Error("Unknown local route.");
    const headers = {};
    if (this.token) headers.Authorization = "Bearer " + this.token;
    if (key) headers["Idempotency-Key"] = key;
    if (body) headers["Content-Type"] = "application/json";
    const attempts = key ? 2 : 1;
    for (let attempt = 1; attempt <= attempts; attempt++) {
      try {
        const result = await this.transport(path, {
          method, headers, body: JSON.stringify(body), redirect: "error",
          signal: AbortSignal.timeout(5000), credentials: "omit"
        });
        if (result.status === 204) return;
        const data = await result.json();
        if (!result.ok) {
          throw new RequestError(data.error?.message || "Local service error.", result.status);
        }
        return data;
      } catch (error) {
        if (error instanceof RequestError) throw error;
        if (attempt === attempts) throw new RequestError("Check the local server and try again.", 0);
      }
    }
  }

  async start() {
    const result = await this.request("/v1/sessions", "POST", {});
    this.token = result.token;
  }

  async end() {
    if (this.token) await this.request("/v1/sessions/current", "DELETE");
    this.token = null;
  }

  async wait(path, initial, control) {
    let state = initial;
    const deadline = Date.now() + 15000;
    while (["queued", "running"].includes(state.status)) {
      if (Date.now() > deadline) throw new Error("The local job exceeded its time budget.");
      control.progress(state.status);
      await new Promise(resolve => setTimeout(resolve, 90));
      state = await this.request(path, control.cancelled ? "DELETE" : "GET");
    }
    if (state.status === "cancelled") throw new Error("Run cancelled.");
    if (state.status !== "succeeded") {
      throw new Error(state.error === "JOB_TIMEOUT" ? "Job timed out." : "Unable to complete this job. Check local dependencies.");
    }
    return state;
  }

  async replay(input, control) {
    const base = "/v1/scenarios/runs";
    const started = await this.request(base, "POST", {
      scenario_id: input.scenario, seed: input.seed
    }, crypto.randomUUID());
    const run = await this.wait(base + "/" + started.run_id, started, control);
    if (control.cancelled) throw new Error("Run cancelled before investigation.");
    if (!run.incident) return {run, job: null};
    control.investigating = true;
    const path = "/v1/incidents/" + run.incident.incident_id + "/investigations";
    const job = await this.request(path, "POST", {
      policy_id: "triage-v1", max_steps: input.steps
    }, crypto.randomUUID());
    return {run, job: await this.wait("/v1/investigations/" + job.job_id, job, control)};
  }

  async load(item) {
    const run = await this.request("/v1/scenarios/runs/" + item.runId);
    const job = item.jobId ? await this.request("/v1/investigations/" + item.jobId) : null;
    if (run.status !== "succeeded" || Boolean(job) !== Boolean(run.incident) ||
        (job && (job.status !== "succeeded" || job.incident_id !== run.incident.incident_id ||
        run.replay_id !== job.report?.run_id))) {
      throw new Error("History does not match this replay.");
    }
    return {run, job};
  }

  evidence(jobId, eventId) {
    return this.request("/v1/evidence/" + eventId + "?job_id=" + jobId);
  }

  decide(job, decision) {
    const action = job.report.proposal;
    if (!action || job.report.status !== "complete") throw new Error("No eligible proposal.");
    return this.request("/v1/actions/" + action.action_id + "/approval", "POST", {
      job_id: job.job_id, decision
    });
  }
}

export function timeAt(tick, seconds) {
  const elapsed = tick * seconds;
  return [Math.floor(elapsed / 60), elapsed % 60].map(x => String(x).padStart(2, "0")).join(":");
}
