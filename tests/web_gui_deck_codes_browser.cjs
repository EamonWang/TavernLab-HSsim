// Run against an isolated TavernLab test server with an empty account database.
"use strict";
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const code = "AAECAf0EAt++A+C+Aw7HuAPJuAPzuwP0uwP3uwP4uwPWvgPXvgPYvgPZvgPcvgPdvgPevgOzxAMAAA==";

async function run() {
  const origin = process.env.TAVERNLAB_TEST_ORIGIN;
  assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);
  const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH });
  try {
    const context = await browser.newContext({ permissions: ["clipboard-read", "clipboard-write"] });
    const login = await context.request.post(origin + "/api/account/register", {
      headers: { Origin: origin }, data: { username: "DeckPreview", password: "temporary-test-password" },
    });
    assert.equal(login.status(), 200);
    const page = await context.newPage();
    page.setDefaultTimeout(30000);
    const errors = [];
    page.on("pageerror", err => errors.push(err.message));
    await page.route("**/catalog/assets/**", route => route.abort());
    await page.goto(origin + "/collection");
    await page.click('[data-action="import-deck"]');
    await page.fill("#deck-code-text", "not a deck");
    await page.click("#deck-code-check");
    await page.locator("#deck-code-status").filter({ hasText: "无效" }).waitFor();
    await page.fill("#deck-code-text", "### 法师测试\n# Notes\n" + code);
    await page.click("#deck-code-check");
    await page.waitForSelector("#deck-code-summary");
    assert.match(await page.innerText("#deck-code-summary"), /30 \/ 30/);
    await page.selectOption("#deck-code-version", "BLACK_TEMPLE");
    await page.click("#deck-code-apply");
    assert.equal(await page.inputValue("#deck-name"), "法师测试");
    assert.equal(await page.inputValue("#deck-version"), "BLACK_TEMPLE");
    assert.equal(await page.locator("#deck-list li").count(), 0);
    await page.click('[data-action="save-deck"]');
    await page.waitForSelector("#deck-list li");
    await page.click('[data-action="share-deck"]');
    await page.click("#deck-code-copy");
    await page.waitForFunction(expected => navigator.clipboard.readText().then(value => value === expected), code);
    await page.click("#deck-code-share");
    await page.waitForFunction(() => navigator.clipboard.readText().then(value => value.includes("TavernLab-Version: BLACK_TEMPLE")));
    await page.click("#deck-code-close");
    await page.setViewportSize({ width: 390, height: 844 });
    page.once("dialog", dialog => dialog.accept());
    await page.click('[data-testid="new-deck"]');
    await page.waitForSelector("#deck-code-apply");
    assert.equal(await page.inputValue("#deck-code-version"), "BLACK_TEMPLE");
    assert(await page.locator("#deck-code-dialog").evaluate(el => el.scrollWidth <= el.clientWidth));
    await page.click("#deck-code-apply");
    await page.click('[data-action="save-deck"]');
    await page.waitForSelector("#deck-list li:nth-child(2)");
    await Promise.all([
      page.waitForResponse(res => res.url().includes("/api/decks?locale=enUS")),
      page.click('[data-locale="enUS"]'),
    ]);
    await page.click('[data-action="import-deck"]');
    await page.fill("#deck-code-text", "AAECAf0EAt++A+C+Aw7JuAPzuwP0uwP3uwP4uwPWvgPXvgPYvgPZvgPcvgPdvgPevgOzxAP/wdcvAAA=");
    await page.click("#deck-code-check");
    await page.waitForSelector("#deck-code-apply");
    assert.match(await page.innerText("#deck-code-warning"), /99999999 ×2/);
    assert.equal(await page.innerText("#deck-code-apply"), "Import as draft");
    await page.click("#deck-code-apply");
    assert.equal(await page.innerText("#card-count"), "28 / 30");
    await page.click('[data-action="save-deck"]');
    await page.waitForSelector("#deck-list li:nth-child(3)");
    assert(await page.locator("#collection-battle-link").isHidden());
    assert.deepEqual(errors, []);
    console.log("Clipboard round trip, mobile layout, independent saves and missing-card draft passed.");
  } finally {
    await browser.close();
  }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
