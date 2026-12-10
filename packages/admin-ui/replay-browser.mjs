// Drive the production console while the qualification harness dispatches native workers.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createInterface } from "node:readline";
import { chromium } from "playwright";

const browser = await chromium.launch({
  executablePath: process.env.DETECTBRIDGE_CHROME || undefined,
});
const page = await browser.newPage();
page.setDefaultTimeout(30000);
const lines = createInterface({ input: process.stdin });
const exact = (role, name) => page.getByRole(role, { name, exact: true });
async function press(element) {
  await element.focus();
  await element.page().keyboard.press("Enter");
}
async function reveal(locator) {
  await locator.waitFor({ state: "attached" });
  const closed = locator.locator("xpath=ancestor::details[not(@open)]");
  while (await closed.count())
    await press(closed.first().locator(":scope > summary"));
}
async function login(token, tab = page) {
  await tab.getByLabel("Bearer credential").fill(token);
  await press(tab.getByRole("button", { name: "Connect", exact: true }));
  await tab.getByRole("button", { name: "Disconnect", exact: true }).waitFor();
}
const response = (method, path) =>
  page.waitForResponse(
    (r) =>
      r.request().method() === method && new URL(r.url()).pathname === path,
  );
const workflow = (tab) =>
  tab.getByRole("region", { name: "Detection workflow" });
const kind = (graph, type) => graph.locator(`button[data-node-kind="${type}"]`);
async function verifyEdge(graph, from, to) {
  const endpoints = [
    await from.getAttribute("data-node-id"),
    await to.getAttribute("data-node-id"),
  ];
  assert.ok(endpoints.every(Boolean));
  const matches = await graph
    .locator("svg path[data-edge-from][data-edge-to]")
    .evaluateAll(
      (paths, [a, b]) =>
        paths.filter(
          (p) =>
            p.dataset.edgeFrom === a &&
            p.dataset.edgeTo === b &&
            p.getTotalLength() > 0,
        ).length,
      endpoints,
    );
  assert.equal(matches, 1, "expected one drawn evidence relationship");
}
async function inspectNode(tab, node, target, index) {
  await press(node);
  await tab.waitForFunction(
    ({ kind, index }) => {
      const inspector = document.activeElement?.closest("[data-inspector]");
      return (
        inspector?.getAttribute("data-inspector") === kind &&
        (index === undefined ||
          inspector.getAttribute("data-index") === String(index))
      );
    },
    { kind: target, index },
  );
  assert.equal(await node.getAttribute("aria-pressed"), "true");
}
async function verifyEvaluatedGraph(tab, detail, expected) {
  const graph = workflow(tab);
  const inputs = kind(graph, "input"),
    event = kind(graph, "event"),
    evaluation = kind(graph, "evaluation");
  const manifest = kind(graph, "manifest"),
    rule = kind(graph, "rule"),
    detection = kind(graph, "detection");
  await graph.waitFor();
  const first = inputs.first();
  await first.focus();
  await tab.keyboard.press("End");
  assert.ok(
    await graph
      .locator("button[data-node-id]")
      .last()
      .evaluate((el) => el === document.activeElement),
  );
  await tab.keyboard.press("Home");
  assert.ok(await first.evaluate((el) => el === document.activeElement));
  const candidates = await graph
    .locator("button[data-node-id]")
    .evaluateAll((nodes) =>
      nodes.map((n) => {
        const box = n.getBoundingClientRect();
        return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
      }),
    );
  const vertical = candidates.some((b) => b.y > candidates[0].y + 1);
  await tab.keyboard.press(vertical ? "ArrowDown" : "ArrowRight");
  assert.ok(await graph.locator("button[data-node-id]:focus").count());
  assert.ok(!(await first.evaluate((el) => el === document.activeElement)));
  assert.ok(
    await tab.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth + 1,
    ),
    "workflow overflowed the page viewport",
  );
  assert.equal(await inputs.count(), expected.original_logs.length);
  for (const loc of [event, evaluation, rule, detection])
    assert.equal(await loc.count(), 1);
  const grouped = expected.original_logs.length > 1;
  assert.equal(await manifest.count(), grouped ? 1 : 0);
  if (grouped) await verifyEdge(graph, manifest, event);
  await verifyEdge(graph, event, evaluation);
  await verifyEdge(graph, evaluation, rule);
  await verifyEdge(graph, rule, detection);
  assert.deepEqual(
    detail.linked_member_indices,
    expected.original_logs.map((_, i) => i),
  );
  assert.deepEqual(
    detail.member_previews,
    expected.original_logs.map((raw) => [...raw].slice(0, 96).join("")),
  );
  const manifestOutput = detail.outputs.find((o) => o.kind === "manifest");
  if (grouped) {
    assert.equal(detail.linked_manifest_output_id, manifestOutput.id);
    assert.equal(detail.pipeline_diagnostics.closure, "timeout");
  } else {
    assert.equal(detail.linked_manifest_output_id, null);
  }
  const authored = expected.rule_evidence.yaml;
  const ruleId = /^id: ([0-9a-f-]+)$/m.exec(authored)[1];
  const sha = (input) => createHash("sha256").update(input).digest("hex");
  const revision = sha(authored);
  const detectionId =
    "sha256:" +
    sha(
      JSON.stringify([
        "detectbridge.p13.detection/1",
        detail.processing_id,
        ruleId,
        revision,
      ]),
    );
  assert.ok(
    detail.matches.some(
      (m) =>
        m.id === ruleId &&
        m.revision === revision &&
        m.detection_id === detectionId,
    ),
  );
  const outputIndex = detail.outputs.findIndex(
    (o) => o.kind === "detection" && o.inner_key === detectionId,
  );
  assert.ok(outputIndex >= 0);
  for (const [i, raw] of expected.original_logs.entries()) {
    const step = inputs.nth(i);
    await verifyEdge(graph, step, grouped ? manifest : event);
    await inspectNode(tab, step, "member");
    await tab.waitForFunction(
      (text) =>
        document.querySelector("pre[data-original]")?.textContent === text,
      raw,
    );
  }
  if (grouped) {
    const index = detail.outputs.indexOf(manifestOutput);
    await inspectNode(tab, manifest, "output", index);
    const section = tab.locator(
      `[data-inspector="output"][data-index="${index}"]`,
    );
    if (!(await section.locator("pre").isVisible()))
      await press(section.locator("summary"));
    const receipt = JSON.parse(await section.locator("pre").innerText());
    assert.equal(receipt.id, detail.linked_manifest_output_id);
    assert.equal(receipt.inner_key, expected.late_evidence.manifest);
  }
  await inspectNode(tab, event, "normalized");
  await inspectNode(tab, evaluation, "evaluation");
  await inspectNode(tab, rule, "match", 0);
  const explanation = tab.getByLabel("Why this rule matched", { exact: true });
  await explanation.waitFor();
  assert.ok(
    (await explanation.innerText()).includes(expected.rule_evidence.field),
  );
  const ruleUrl = tab.url();
  await inspectNode(tab, detection, "output", outputIndex);
  const outputUrl = tab.url();
  const target = tab.locator(
    `[data-inspector="output"][data-index="${outputIndex}"]`,
  );
  const identifiers = target.locator("pre");
  if (!(await identifiers.isVisible())) await press(target.locator("summary"));
  await identifiers.waitFor();
  const shown = JSON.parse(await identifiers.innerText());
  assert.equal(shown.id, detail.outputs[outputIndex].id);
  assert.equal(shown.inner_key, detectionId);
  const physical = detail.outputs[outputIndex].reference;
  assert.deepEqual(shown.reference, physical);
  await tab.keyboard.press("Escape");
  assert.ok(await detection.evaluate((el) => el === document.activeElement));
  await tab.goBack();
  await tab.waitForURL(ruleUrl);
  assert.equal(await rule.getAttribute("aria-pressed"), "true");
  await tab.goForward();
  await tab.waitForURL(outputUrl);
  assert.equal(await detection.getAttribute("aria-pressed"), "true");
  return {
    inputs: await inputs.count(),
    assembly: grouped,
    member_previews_verified: detail.member_previews.length,
    ...(grouped && { closure: detail.pipeline_diagnostics.closure }),
    exact_detection: true,
  };
}
async function verifyLate(timeline, token, expected) {
  const tab = await browser.newPage({ viewport: { width: 390, height: 844 } });
  try {
    await tab.goto(timeline);
    await login(token, tab);
    const pending = tab.waitForResponse(
      (r) => new URL(r.url()).pathname === "/v1/console/inputs",
    );
    await press(
      tab.getByRole("link", { name: "Retained inputs", exact: true }),
    );
    const listing = await (await pending).json();
    const receipt = expected.late_evidence.receipt;
    const rows = listing.items.filter(
      (row) =>
        row.unit_id == null &&
        row.members?.some(
          ({ reference: ref }) =>
            ref &&
            ["topic", "topic_id", "partition", "offset", "value_sha256"].every(
              (k) => ref[k] === receipt[k],
            ),
        ),
    );
    assert.equal(rows.length, 1);
    const detailResponse = tab.waitForResponse((r) =>
      new URL(r.url()).pathname.startsWith("/v1/console/events/"),
    );
    await press(
      tab.locator('tr[data-occurrence="' + rows[0].id + '"] a').first(),
    );
    const detail = await (await detailResponse).json();
    assert.equal(detail.event_id, null);
    const graph = workflow(tab),
      input = kind(graph, "input");
    await graph.waitFor();
    assert.equal(await input.count(), 1);
    for (const absent of [
      "manifest",
      "event",
      "evaluation",
      "rule",
      "detection",
      "output",
    ])
      assert.equal(await kind(graph, absent).count(), 0);
    await inspectNode(tab, input, "member");
    await tab.waitForFunction(
      (text) =>
        document.querySelector("pre[data-original]")?.textContent === text,
      expected.late_evidence.log,
    );
    const disposition = detail.dispositions.findIndex(
      (d) =>
        d.code === "late_evidence" &&
        d.original_event_id === expected.event_id &&
        d.original_manifest_id === expected.late_evidence.manifest,
    );
    assert.ok(disposition >= 0);
    const late = kind(graph, "disposition").nth(disposition);
    await verifyEdge(graph, input, late);
    await inspectNode(tab, late, "disposition", disposition);
    return true;
  } finally {
    await tab.close();
  }
}
let trace, timeline, preview, accepted, stage;
async function run(c) {
  if (c.op === "open") {
    await page.goto(c.url);
    await login(c.token);
    await press(exact("link", "Overview"));
    await exact("heading", "Pipeline observations").waitFor();
    if (c.topic) {
      // Open the measurement covering the tested original's physical offset.
      await page.getByLabel("Partition", { exact: true }).selectOption(c.topic);
      const intervals = page.getByRole("link", {
        name: /^Inspect \d+ pending records at /,
      });
      await intervals.first().waitFor();
      const links = await intervals.evaluateAll((nodes) =>
        nodes.map((n) => [
          n.getAttribute("href"),
          n.getAttribute("aria-label"),
        ]),
      );
      const found = links
        .filter(([href]) => {
          const p = new URLSearchParams(href.slice(1));
          return (
            Number(p.get("offset_start")) <= c.offset &&
            c.offset < Number(p.get("offset_end"))
          );
        })
        .sort(
          (a, b) => Number(b[1].split(" ")[1]) - Number(a[1].split(" ")[1]),
        );
      assert.ok(found.length, "no observed backlog covers input");
      await press(exact("link", found[0][1]).first());
    } else {
      await press(exact("link", "Events & detections"));
    }
    stage = "timeline filters";
    const filter = page.getByLabel("Original run", { exact: true });
    await reveal(filter);
    await filter.fill(c.expected.original_run_id);
    await press(exact("button", "Apply filters"));
    const event = page
      .locator('tr[data-event="' + c.expected.event_id + '"] a')
      .first();
    await event.waitFor();
    await page.waitForFunction((run) => {
      const p = new URLSearchParams(location.hash.slice(1));
      return p.get("run") === run && p.has("snapshot") && !p.has("event");
    }, c.expected.original_run_id);
    timeline = page.url();
    const detail = page.waitForResponse((r) =>
      new URL(r.url()).pathname.startsWith("/v1/console/events/"),
    );
    await press(event);
    trace = await (await detail).json();
    assert.equal(trace.event_id, c.expected.event_id);
    assert.equal(trace.run, c.expected.original_run_id);
    assert.deepEqual(trace.counts, c.expected.original_counts);
    if (c.expected.command_sha256)
      assert.equal(trace.command_sha256, c.expected.command_sha256);
    const panel = exact("complementary", "Processing trace");
    stage = "original log evidence";
    const original = panel.locator("pre[data-original]");
    await original.waitFor();
    assert.ok(trace.members.length && trace.unit_id && trace.versions);
    assert.equal(trace.members.length, c.expected.original_logs.length);
    const visible = await page.locator("body").innerText();
    for (const digest of [
      trace.command_sha256,
      trace.bundle_sha256,
      ...trace.members.map((m) => m.evidence_sha256),
    ]) {
      assert.ok(
        digest && !visible.includes(digest),
        "technical digest is visible before disclosure",
      );
    }
    const graphChecks = {};
    for (const [layout, viewport] of Object.entries({
      desktop: { width: 1440, height: 900 },
      mobile: { width: 390, height: 844 },
    })) {
      stage = layout + " workflow graph";
      await page.setViewportSize(viewport);
      graphChecks[layout] = await verifyEvaluatedGraph(page, trace, c.expected);
    }
    await page.setViewportSize({ width: 1440, height: 900 });
    const late = c.expected.late_evidence
      ? await verifyLate(timeline, c.token, c.expected)
      : null;
    await inspectNode(page, kind(workflow(page), "rule"), "match", 0);
    stage = "recorded rule explanation";
    const rule = c.expected.rule_evidence;
    const explanation = panel.getByLabel("Why this rule matched", {
      exact: true,
    });
    await explanation.waitFor();
    assert.ok(
      await panel
        .locator('[data-inspector="match"]')
        .getByText(rule.title, { exact: true })
        .first()
        .isVisible(),
    );
    const reason = await explanation.innerText();
    assert.ok(reason.includes(rule.field), "normalized rule field missing");
    assert.ok(reason.includes("Observed in event"), "event comparison missing");
    assert.ok(
      reason.split(rule.value).length >= 3,
      "expected and observed values must both be visible",
    );
    assert.ok(
      reason.includes("Condition true"),
      "rule condition result missing",
    );
    const source = explanation.locator("details").filter({
      has: page.getByText("View original Sigma rule", { exact: true }),
    });
    await press(source.locator(":scope > summary"));
    assert.equal(await source.locator("pre").textContent(), rule.yaml);
    stage = "trace identifiers";
    const command = panel
      .getByText(trace.command_sha256, { exact: true })
      .first();
    assert.equal(await command.isVisible(), false);
    await press(
      panel.getByText("Trace identifiers and versions", { exact: true }),
    );
    await command.waitFor();
    await press(exact("link", "Select retained inputs"));
    return {
      unit_id: trace.unit_id,
      original_logs_verified: c.expected.original_logs.length,
      graph: { layouts: graphChecks, late_disposition_checked: late },
      explained_rule_field: rule.field,
      members: trace.members.map(({ reference }) => ({ reference })),
      command_sha256: trace.command_sha256,
      outputs: trace.outputs,
    };
  }
  if (c.op === "launch") {
    const unit = page.locator(
      'input[type="checkbox"][value="' + trace.unit_id + '"]',
    );
    await unit.waitFor();
    if (!(await unit.isChecked())) {
      await unit.focus();
      await page.keyboard.press("Space");
    }
    await page.getByLabel("Replay mode").selectOption(c.mode);
    if (c.mode === "current")
      await page.getByLabel("Current policy bundle").selectOption(c.bundle);
    const pending = response("POST", "/v1/console/replay-previews");
    await press(exact("button", "Preview replay"));
    preview = await (await pending).json();
    assert.equal(preview.run, trace.run);
    assert.equal(preview.input_count, trace.members.length);
    assert.equal(preview.units, 1);
    assert.deepEqual(preview.original_commands, [trace.command_sha256]);
    if (c.mode === "current") assert.equal(preview.bundle_sha256, c.bundle);
    await press(page.getByText("Preview identifiers", { exact: true }));
    await page
      .getByText(preview.request_sha256, { exact: true })
      .first()
      .waitFor();
    const launch = exact("button", "Launch replay");
    let key;
    if (c.drop) {
      const body = {
        operation: "replay",
        arguments: {
          mode: preview.mode,
          request_sha256: preview.request_sha256,
        },
      };
      assert.equal(
        await page.evaluate(
          async (body) =>
            (
              await fetch("/v1/jobs", {
                method: "POST",
                headers: {
                  "Content-Type": "application/json",
                  "Idempotency-Key": crypto.randomUUID(),
                  Authorization: "Bearer invalid",
                },
                body: JSON.stringify(body),
              })
            ).status,
          body,
        ),
        401,
      );
      await page.route(
        "**/v1/jobs",
        async (route) => {
          const res = await route.fetch();
          assert.equal(res.status(), 202);
          accepted = await res.json();
          key = await route.request().headerValue("Idempotency-Key");
          await route.abort("failed");
        },
        { times: 1 },
      );
      await press(launch);
      await page.getByRole("alert").waitFor();
      await page.reload();
      await login(c.token);
      const retry = response("POST", "/v1/jobs");
      await press(exact("button", "Retry outstanding submission"));
      const res = await retry;
      assert.equal(res.status(), 200);
      assert.equal(await res.request().headerValue("Idempotency-Key"), key);
      assert.equal((await res.json()).id, accepted.id);
    } else {
      const submitted = response("POST", "/v1/jobs");
      await press(launch);
      const res = await submitted;
      assert.equal(res.status(), 202);
      accepted = await res.json();
    }
    await press(
      exact("region", "Isolated results").getByText("Replay identifiers", {
        exact: true,
      }),
    );
    await exact("region", "Isolated results")
      .getByText(accepted.id, { exact: true })
      .waitFor();
    return { id: accepted.id, preview };
  }
  if (c.op === "partial" || c.op === "failure" || c.op === "missing") {
    const panel = exact("region", "Isolated results");
    const received = response(
      "GET",
      "/v1/console/replays/" + accepted.id + "/results",
    );
    await press(exact("button", "Refresh results"));
    const reply = await received;
    const data = await reply.json();
    if (c.op === "missing") {
      assert.equal(reply.status(), 410);
      assert.equal(data.error.code, "replay_evidence_unavailable");
      await panel.getByText("Query unavailable", { exact: true }).waitFor();
    } else if (c.op === "partial") {
      assert.equal(data.state, "running");
      assert.equal(data.committed_units, 1);
      assert.ok(data.total_units > 1);
      assert.equal(data.items.length, 1);
      await reveal(
        panel.getByText(data.items[0].result_sha256, { exact: true }),
      );
      await panel
        .getByText(data.items[0].result_sha256, { exact: true })
        .waitFor();
      return data.items[0].result_sha256;
    } else {
      assert.equal(data.state, "failed");
      assert.equal(data.error, c.error);
      assert.equal(data.items.length, 0);
      await panel
        .getByText(c.error.replaceAll("_", " "), { exact: true })
        .waitFor();
    }
    return true;
  }
  if (c.op === "finish") {
    const panel = exact("region", "Isolated results");
    const received = response(
      "GET",
      "/v1/console/replays/" + accepted.id + "/results",
    );
    await press(exact("button", "Refresh results"));
    const data = await (await received).json();
    assert.equal(data.run_id, accepted.id);
    assert.equal(data.state, "succeeded");
    assert.equal(data.archive_prefix_sha256, preview.archive_prefix_sha256);
    assert.equal(data.total_units, data.committed_units);
    const output = data.items
      .flatMap((x) => x.outputs)
      .filter((x) => x.kind === "tagged");
    assert.equal(output.length, 1);
    assert.equal(output[0].event_id, trace.event_id);
    assert.deepEqual(output[0].counts, c.counts);
    await reveal(panel.getByText(output[0].id, { exact: true }).first());
    await panel.getByText(output[0].id, { exact: true }).waitFor();
    for (const item of data.items) {
      const digest = panel.getByText(item.result_sha256, { exact: true });
      await reveal(digest);
      await digest.waitFor();
    }
    return {
      processing_id: output[0].id,
      result_sha256: data.items.map((r) => r.result_sha256),
      units: data.total_units,
    };
  }
  if (c.op === "back") {
    // Return via the browser's own history, retaining the pinned first-page filters.
    const maxHistory = await page.evaluate(() => history.length);
    for (let i = 0; i < maxHistory && page.url() !== timeline; i++) {
      await page.goBack();
      await page.waitForFunction(() => document.readyState === "complete");
    }
    const current = new URLSearchParams(new URL(page.url()).hash.slice(1));
    const expected = new URLSearchParams(new URL(timeline).hash.slice(1));
    assert.equal(
      page.url(),
      timeline,
      "restored view=" +
        current.get("view") +
        "; expected=" +
        expected.get("view") +
        "; changed keys=" +
        [...expected]
          .filter(([k, v]) => current.get(k) !== v)
          .map(([k]) => k)
          .join(","),
    );

    await page
      .locator('tr[data-event="' + trace.event_id + '"] a')
      .first()
      .waitFor();
    return true;
  }
  throw Error("unknown_browser_command");
}
try {
  for await (const line of lines) {
    let c;
    try {
      c = JSON.parse(line);
      stage = c.op;
      const result = await run(c);
      console.log(JSON.stringify({ result }));
    } catch (error) {
      console.log(
        JSON.stringify({
          failure: stage,
          error: error.name,
          // Keep credentials and request data out of public qualification logs.
          detail: String(error.message)
            .split("\n")[0]
            .slice(0, 140)
            .replace(/[0-9a-f]{64}/g, "[digest]"),
        }),
      );
      break;
    }
  }
} finally {
  await browser.close();
}
