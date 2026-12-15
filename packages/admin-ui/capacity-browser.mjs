import { chromium } from "playwright";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const data = JSON.parse(readFileSync(0, "utf8"));
const browser = await chromium.launch({
  executablePath: process.env.DETECTBRIDGE_CHROME || undefined,
});
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(10000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(data.url + "/#view=capacity");
  assert.equal(
    (await page.request.get(data.url + "/v1/console/capacity")).status(),
    401,
  );
  await page.getByLabel("Bearer credential").fill(data.token);
  await page.getByRole("button", { name: "Connect" }).press("Enter");
  await page.getByText(/Measurement evidence is unavailable/).waitFor();
  const picker = page.getByLabel("Measured run");
  await picker.press("2");
  await page.getByRole("heading", { name: "Load points" }).waitFor();
  const rows = page
    .getByRole("region", { name: "Load point table" })
    .locator("tbody tr");
  assert.equal(await rows.count(), 6);
  const fmt = (x) =>
    new Intl.NumberFormat("en-US", { maximumFractionDigits: 3 }).format(x);
  for (const [i, b] of data.bursts.entries()) {
    const last = b.samples.at(-1);
    const values = [
      last.at < 20e9 ? b.offsets.length / 20 : 0,
      (last.at - b.offer) / 1e9,
      Math.max(...b.samples.map((s) => s.memory)) / 1048576,
      Math.max(
        ...b.samples.map((s) =>
          s.topics.reduce(
            (total, [end, committed]) => total + end - committed,
            0,
          ),
        ),
      ),
    ].map(fmt);
    const row = rows.nth(i);
    assert.deepEqual(
      (await row.locator("td").allTextContents()).slice(2),
      values,
    );
    await row.getByRole("button").press("Enter");
    assert.deepEqual(
      await page
        .locator(".capacity-plots button[aria-pressed=true] span")
        .allTextContents(),
      values,
    );
    await page.getByText(b.utc, { exact: false }).first().waitFor();
  }
  if (data.capture) {
    await page.screenshot({ path: data.capture, fullPage: true });
  }
  await page.getByText("Point values and evidence digests").press("Enter");
  await page
    .locator("details[open] pre")
    .filter({ hasText: data.bursts.at(-1).readback })
    .waitFor();
  await page.setViewportSize({ width: 360, height: 780 });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await page.getByText("Point values and evidence digests").press("Enter");
  await page.locator(".capacity-plots button").first().press("Enter");
  assert.equal(
    await rows.first().getByRole("button").getAttribute("aria-pressed"),
    "true",
  );
  if (data.narrow) {
    await page.screenshot({ path: data.narrow, fullPage: true });
  }
  await picker.press("3");
  await page
    .getByText(/Measurement evidence is invalid or incomplete/)
    .waitFor();
  assert.equal(await rows.count(), 0);
  assert.deepEqual(errors, []);
  console.log(
    "PASS: six measured points, keyboard, 360px, evidence states and authorization",
  );
} finally {
  await browser.close();
}
