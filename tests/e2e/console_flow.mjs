// Exercise the actual front-end transport against a disposable live API.
// This test never connects to the developer's usual ledger.
import assert from "node:assert/strict";
import {ConsoleClient, timeAt} from "../../web/console/client.mjs";

const origin = new URL(process.argv[2]);
assert.equal(origin.hostname, "127.0.0.1");
const transport = (path, options) => fetch(new URL(path, origin), {
  ...options, headers: {...options.headers, Origin: origin.origin}
});

let lost = false;
let retryKey;
const client = new ConsoleClient(null, async (path, options) => {
  const response = await transport(path, options);
  if (path === "/v1/scenarios/runs" && !lost) {
    retryKey = options.headers["Idempotency-Key"];
    lost = true;
    await response.arrayBuffer();
    throw new Error("Deliberately drop a successful submission response");
  }
  if (retryKey && path === "/v1/scenarios/runs") {
    assert.equal(options.headers["Idempotency-Key"],retryKey);
    retryKey = null;
  }
  return response;
});
const control = () => ({cancelled: false, progress(state) {
  assert.ok(["queued","running"].includes(state));
}});
await client.start();
try {
  const data = await client.replay({scenario:"db-pool",seed:42,steps:8}, control());
  const {run,job} = data;
  assert.equal(retryKey,null);
  assert.equal((await client.request("/v1/incidents")).items.length,1);
  assert.equal(timeAt(run.incident.opened_tick, run.window_seconds),"02:10");
  assert.equal(job.report.hypotheses[0].service,"database");
  assert.equal(job.receipt,null);
  for (const event of job.report.evidence) {
    assert.deepEqual(await client.evidence(job.job_id,event.id),event);
  }
  const receipt = await client.decide(job,"decline");
  assert.equal(receipt.simulation,null);
  assert.deepEqual(await client.decide(job,"decline"),receipt);
  await assert.rejects(client.decide(job,"approve"), e => e.status === 409);
  const refreshed = await client.load({runId:run.run_id,jobId:job.job_id});
  assert.deepEqual(refreshed.job.receipt,receipt);
  assert.ok(!JSON.stringify(refreshed).includes(client.token));
  const partial = await client.replay({scenario:"upstream-timeout",seed:11,steps:1},control());
  assert.equal(partial.job.report.reason,"step_limit");
  assert.throws(() => client.decide(partial.job,"approve"));
  await assert.rejects(client.load({runId:run.run_id}), /History does not match/);
  await assert.rejects(client.load({runId:run.run_id,jobId:partial.job.job_id}), /History does not match/);
  const cache = await client.replay({scenario:"cache-down",seed:7,steps:8},control());
  const simulation = await client.decide(cache.job,"approve");
  assert.equal(simulation.simulation.rejected_trace_ids.length,5);
  for (const scenario of ["normal","noisy-normal"]) {
    const healthy = await client.replay({scenario,seed:42,steps:8},control());
    assert.equal(healthy.run.incident,null);
    assert.equal(healthy.job,null);
  }
} finally {
  await client.end();
}
await assert.rejects(client.request("/v1/incidents"),e => e.status === 401);
console.log("verified-session");
