// Qualification driver. Its private stdin carries the temporary bearer.
import { chromium } from "playwright";
import { createInterface } from "node:readline";
import assert from "node:assert/strict";
const browser = await chromium.launch({
  executablePath: process.env.DETECTBRIDGE_CHROME || undefined,
});
const page = await browser.newPage();
page.setDefaultTimeout(15000);
const lines = createInterface({ input: process.stdin });
const button = (name) => page.getByRole("button", { name, exact: true });
const press = async (name) => {
  await button(name).focus();
  await page.keyboard.press("Enter");
};
async function reveal(locator) {
  await locator.first().waitFor({ state: "attached" });
  const closed = locator.first().locator("xpath=ancestor::details[not(@open)]");
  while (await closed.count()) {
    await closed.first().locator(":scope > summary").focus();
    await page.keyboard.press("Enter");
  }
}
let submittedKey;
async function command(c) {
  switch (c.op) {
    case "open":
      await page.goto(c.url);
      break;
    case "login":
      await page.getByLabel("Bearer credential").fill(c.token);
      await press("Connect");
      await button("Disconnect").waitFor();
      break;
    case "input":
      await reveal(page.getByLabel(c.label, { exact: true }));
      await page.getByLabel(c.label, { exact: true }).fill(c.value);
      break;
    case "link": {
      const target = /^sha256:[a-f0-9]{64}$/.test(c.label)
        ? page.locator('tr[data-event="' + c.label + '"] a').first()
        : page.getByRole("link", { name: c.label, exact: true });
      await target.focus();
      await page.keyboard.press("Enter");
      break;
    }
    case "back":
      await page.goBack();
      break;
    case "timeline": {
      const table = page.getByRole("table").filter({
        has: page.getByRole("columnheader", { name: "Recorded outcomes" }),
      });
      await page.waitForFunction(() => {
        const params = new URLSearchParams(location.hash.slice(1));
        return (
          params.has("snapshot") &&
          document.querySelector("table[data-route]")?.dataset.route ===
            params.toString()
        );
      });
      await table.first().waitFor();
      const rows = await table.locator("tbody tr").evaluateAll((items) =>
        items.map((tr) => ({
          id: tr.dataset.occurrence,
          run: tr.dataset.run,
          event: tr.dataset.event,
        })),
      );
      return {
        rows,
        more: await page
          .getByRole("link", { name: "Next page", exact: true })
          .count(),
        query: Object.fromEntries(
          new URLSearchParams(new URL(page.url()).hash.slice(1)),
        ),
      };
    }
    case "quiet": {
      const chart = page.getByRole("table").filter({
        has: page.getByRole("columnheader", {
          name: "Arrivals (physical records)",
        }),
      });
      await chart.getByRole("row").last().waitFor();
      assert.equal(
        await chart
          .getByRole("row")
          .last()
          .getByRole("cell")
          .nth(2)
          .textContent(),
        "0",
      );
      assert.equal(
        await chart
          .getByRole("row")
          .last()
          .getByRole("cell")
          .nth(3)
          .textContent(),
        "0",
      );
      const utc = (t) => new Date(t * 1000).toISOString().replace(".000Z", "Z");
      assert.equal(
        await chart
          .getByRole("row")
          .last()
          .getByRole("cell")
          .nth(4)
          .textContent(),
        "(" + utc(c.start) + ", " + utc(c.end) + "]",
      );
      break;
    }
    case "ruleExplanation": {
      const trace = page.getByRole("complementary", {
        name: "Processing trace",
      });
      const cards = trace.getByRole("article", {
        name: "Why this rule matched",
      });
      await press("Inspect matched rules");
      assert.equal(await cards.count(), 2);
      const card = cards.first();
      assert(await card.evaluate((el) => el === document.activeElement));
      const contents = await card.innerText();
      for (const phrase of [
        "Synthetic account activity",
        "The event satisfied each requirement in this group.",
        "Rule applies to windows · process creation",
        "Detection recorded",
        "All of the following",
        "At least one of the following",
        "Negation of the following condition",
        "Branch result unproven",
        "Field absent from the recorded event",
        "matches wildcard pattern",
        "(case-insensitive)",
      ])
        assert(contents.includes(phrase), phrase);
      const leaf = card.locator(".condition-leaf").first();
      assert.match(
        await leaf.locator("p").innerText(),
        /user.name equals Alice/,
      );
      assert.match(await leaf.locator(".observed-value").innerText(), /ALICE/);
      assert.deepEqual(
        await card
          .locator(".condition-leaf")
          .nth(1)
          .locator(".observed-value code")
          .allTextContents(),
        ["task-a", "task-b"],
      );
      assert(!/[0-9a-f]{64}/.test(contents));
      await cards
        .nth(1)
        .getByText("The original detection output is unavailable.", {
          exact: true,
        })
        .waitFor();
      assert.equal(await cards.nth(1).locator(".condition-leaf").count(), 0);
      const source = card.getByText("View original Sigma rule", {
        exact: true,
      });
      assert.equal(await card.locator("pre").isVisible(), false);
      await source.focus();
      await page.keyboard.press("Enter");
      assert.equal(
        await card.locator("pre").textContent(),
        "title: Synthetic account activity\ndetection:\n  principal:\n    User: Alice\n",
      );
      const clause = leaf.getByText("Inspect clause evidence · user.name", {
        exact: true,
      });
      await clause.focus();
      await page.keyboard.press("Enter");
      const marked = leaf.locator("pre mark");
      await marked.waitFor();
      assert.equal(await marked.textContent(), "ALICE");
      assert.match(await leaf.innerText(), /Mapped source field/);
      await clause.focus();
      await page.keyboard.press("Enter");
      const ids = card.getByText("Rule and detection identifiers", {
        exact: true,
      });
      await ids.focus();
      await page.keyboard.press("Enter");
      await card.getByText("test-rule", { exact: true }).waitFor();
      break;
    }
    case "undecided": {
      const trace = page.getByRole("complementary", {
        name: "Processing trace",
      });
      const original = trace.locator("pre[data-original]");
      await original.waitFor();
      assert.equal(await original.textContent(), c.expected);
      await trace.getByText("Recorded dispositions", { exact: true }).waitFor();
      assert.match(await trace.innerText(), /preservation.*late.evidence/);
      assert(!/[0-9a-f]{64}/.test(await page.locator("body").innerText()));
      assert.equal(
        await trace.getByText("Rule evaluation", { exact: true }).count(),
        0,
      );
      assert.equal(
        await trace
          .getByRole("link", { name: "Select retained inputs" })
          .count(),
        0,
      );
      break;
    }
    case "retention": {
      const response = page.waitForResponse((r) =>
        new URL(r.url()).pathname.startsWith("/v1/console/events/"),
      );
      if (c.open_trace) {
        await command({ op: "link", label: c.event });
      } else await press("Refresh trace");
      const res = await response,
        data = await res.json();
      assert.equal(res.status(), 200);
      const panel = page.getByRole("complementary", {
        name: "Processing trace",
      });
      for (const text of [c.record, c.evidence, "projection only"]) {
        const item = panel.getByText(text, { exact: true }).first();
        if (c.open_trace && text === c.record) {
          await item.waitFor({ state: "attached" });
          assert.equal(await item.isVisible(), false);
        }
        await reveal(item);
        await item.waitFor();
      }
      const blocks = panel.locator(".retention");
      const utc = (t) => new Date(t * 1000).toISOString().replace(".000Z", "Z");
      if (!c.expected.length) {
        assert.equal(data.retention_status, "unavailable");
        assert.ok(Math.abs(Date.now() / 1000 - data.retention_checked_at) < 30);
        await panel
          .getByText(
            "Managed archive receipts unavailable · checked " +
              utc(data.retention_checked_at) +
              ".",
            { exact: true },
          )
          .waitFor();
        assert.equal(await blocks.count(), 0);
        return {
          receipt_status: "unavailable",
          read_at: data.retention_checked_at,
        };
      }
      for (const expected of c.expected) {
        const state =
          expected.state === "retired"
            ? "Retired from this archive"
            : "Retained in this archive";
        const block = blocks.filter({
          has: page.getByText(state, { exact: true }),
        });
        await reveal(
          block.getByText(utc(expected.observed_at), { exact: true }),
        );
        await block
          .getByText(utc(expected.observed_at), { exact: true })
          .waitFor();
        const fields = await block
          .locator("dl div")
          .evaluateAll((rows) =>
            Object.fromEntries(
              rows.map((r) => [
                r.querySelector("dt").textContent,
                r.querySelector("dd").textContent,
              ]),
            ),
          );
        const facts = {
          "Managed archive": expected.managed_id,
          "Archive binding": expected.archive_binding_sha256,
          "Observed at (UTC)": utc(expected.observed_at),
          "Kafka cluster": expected.cluster_id,
          Topic: expected.topic,
          "Topic ID": expected.topic_id,
          Partition: expected.partition,
          Offset: expected.offset,
          "Wire SHA-256": expected.value_sha256,
          "Segment SHA-256": expected.segment_sha256,
          "Retained floor": expected.retained_floor,
          "Retirement sequence": expected.retirement_sequence,
        };
        if (expected.state === "retired") {
          facts["Retired by sequence"] = expected.retired_by_sequence;
          facts["Retirement ID"] = expected.retirement_id;
        }
        for (const [k, v] of Object.entries(facts))
          assert.equal(fields[k], String(v), k);
      }
      assert.equal(await blocks.count(), c.expected.length);
      return {
        receipt_status: "observed",
        occurrences: c.expected.map(({ offset, state, observed_at }) => ({
          offset,
          state,
          observed_at,
        })),
      };
    }
    case "select": {
      const control = page.getByLabel(c.label, { exact: true });
      await reveal(control);
      await control.selectOption(c.value);
      return await control.locator("option:checked").textContent();
    }
    case "press":
      await press(c.label);
      break;
    case "job": {
      const response = page.waitForResponse(
        (r) => r.request().method() === "POST" && r.url().endsWith("/v1/jobs"),
      );
      await press(c.label);
      const received = await response;
      submittedKey = await received.request().headerValue("idempotency-key");
      const job = await received.json();
      assert.ok(job.id);
      await reveal(page.getByText(job.id, { exact: true }));
      await page.getByText(job.id, { exact: true }).first().waitFor();
      return job.id;
    }
    case "text":
      await reveal(page.getByText(c.text, { exact: c.exact ?? false }));
      await page
        .getByText(c.text, { exact: c.exact ?? false })
        .first()
        .waitFor();
      break;
    case "alert": {
      const alert = page.getByRole("alert");
      await alert.waitFor();
      assert.ok((await alert.textContent()).includes(c.text));
      assert.ok(await alert.evaluate((el) => el === document.activeElement));
      break;
    }
    case "drop":
      await page.route(
        "**/v1/jobs",
        async (route) => {
          const response = await route.fetch();
          assert.equal(response.status(), 202);
          await route.abort("failed");
        },
        { times: 1 },
      );
      break;
    case "submittedKey":
      return submittedKey;
    case "deniedMutation":
      return await page.evaluate(
        async () =>
          (
            await fetch("/v1/jobs", {
              method: "POST",
              headers: {
                Authorization: "Bearer invalid",
                "Content-Type": "application/json",
                "Idempotency-Key": crypto.randomUUID(),
              },
              body: JSON.stringify({
                operation: "stage_candidate",
                arguments: { bundle_sha256: "0".repeat(64) },
              }),
            })
          ).status,
      );
    case "reload":
      await page.reload();
      break;
    default:
      throw Error("unknown command");
  }
}
try {
  for await (const line of lines) {
    try {
      const result = await command(JSON.parse(line));
      console.log(JSON.stringify({ result: result ?? null }));
    } catch (err) {
      console.log(JSON.stringify({ failure: err.name }));
      break;
    }
  }
} finally {
  await browser.close();
}
