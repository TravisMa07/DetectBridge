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
      await page.getByLabel(c.label, { exact: true }).fill(c.value);
      break;
    case "link":
      await page.getByRole("link", { name: c.label, exact: true }).focus();
      await page.keyboard.press("Enter");
      break;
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
          event: tr.querySelector("a").getAttribute("aria-label"),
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
    case "select": {
      const control = page.getByLabel(c.label, { exact: true });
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
      await page.getByText(job.id, { exact: true }).waitFor();
      return job.id;
    }
    case "text":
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
