// SPDX-License-Identifier: AGPL-3.0-only
// Cross-PR check for the integrated fork. Neither individual PR imports the other.
import assert from "node:assert/strict";
import test from "node:test";

import { book, initial, record } from "../../studio/frontend/src/features/monitor/electricity.ts";
import { appendSample, windowEnergy } from "../../studio/frontend/src/features/monitor/live-history.ts";

for (const cycles of [1, 18]) {
  test(`same GPU energy across 1 s and 3 s polls over ${cycles * 3} seconds`, () => {
    const base = Date.UTC(2026, 3, 5, 10);
    const start = base + 125;
    const end = base + cycles * 3000;
    const plan = { ...initial, enabled: true, rates: ["8.46"] };
    const ledger = book();
    const readings = [];
    // A 300 W pulse above 40 W idle, with linear 250 ms ramps and 500 ms plateau.
    for (let ms = -200; ms <= end - base; ms += 50) {
      const t = ms % 3000;
      const level = Math.max(0, Math.min(1, (t - 500) / 250, (1500 - t) / 250));
      readings.push([base + ms + 0.25, 40 + 300 * level]);
    }
    let rows = [];
    let prior;
    for (let t = base; t <= end; t += 1000) {
      // The final poll includes the first reading past the right edge.
      const last = t === end ? t + 1 : t - 125;
      const trace = readings.filter(([at]) => at > t - 8000 && at <= last);
      rows = appendSample(rows, { t, gpus: [{ key: "0", powerW: 40 }] }, 60000, trace);
      if ((t - base) % 3000) continue;
      const current = { t, cpu: null, gpu: 40, gpuTrace: trace };
      if (prior) {
        record(ledger, plan, prior, current, "test", [
          { id: "request", start, end: t, done: t === end, tokens: t === end ? 125 : 0 },
        ]);
      }
      prior = current;
    }
    const expected = (40 * (end - start) / 1000 + 300 * 0.75 * cycles) / 3600;
    const dashboard = windowEnergy(rows, start).energyTotals["0"];
    const meter = ledger.generation;
    assert.ok(Math.abs(dashboard - expected) < 1e-10);
    assert.ok(Math.abs(meter.gpu * 1000 - dashboard) < 1e-10);
    assert.ok(Math.abs(meter.cost - expected * 8.46 / 1000) < 1e-10);
    assert.equal(meter.tokens, 125);
    assert.equal(meter.missing, 0);
  });
}
