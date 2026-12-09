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
