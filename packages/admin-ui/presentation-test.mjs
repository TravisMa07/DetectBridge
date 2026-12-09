// Assert uncommon terminal controller observations against the production component.
import { strict as assert } from "node:assert";
import { build } from "esbuild";
import { renderToStaticMarkup } from "react-dom/server";
import { createElement } from "react";
await build({
  entryPoints: ["JobView.tsx"],
  bundle: true,
  packages: "external",
  outfile: "dist/test/JobView.mjs",
  platform: "node",
  format: "esm",
});
const { JobView } = await import("./dist/test/JobView.mjs");
for (const state of ["rejected", "superseded"]) {
  const job = {
    id: "job",
    operation: "activate",
    state: "failed",
    error: "activation_" + state,
    progress: {
      state,
      revision: 3,
      command_sha256: "f".repeat(64),
      participants:
        state === "rejected"
          ? [
              {
                worker_id: "worker-a",
                incarnation: "incarnation-b",
                durable: false,
                rejected: true,
              },
            ]
          : [],
    },
  };
  const html = renderToStaticMarkup(createElement(JobView, { job }));
  assert.ok(html.includes(state) && html.includes(job.progress.command_sha256));
  assert.equal(html.includes("converged"), false);
  if (state === "rejected") assert.match(html, /Worker 1 · Rejected/);
  const visible = html.replace(/<details>.*?<\/details>/gs, "");
  assert.ok(!visible.includes(job.progress.command_sha256));
  assert.ok(
    !visible.includes("worker-a") && !visible.includes("incarnation-b"),
  );
}
for (const [mode, unit] of [
  ["historical", "units"],
  ["current", "schedule steps"],
]) {
  const job = {
    id: "run",
    operation: "replay",
    state: "running",
    progress: { mode, run_id: "run", committed_units: 1, total_units: 2 },
  };
  const html = renderToStaticMarkup(createElement(JobView, { job }));
  assert.ok(html.includes(`1 of 2 ${unit} committed`));
}
