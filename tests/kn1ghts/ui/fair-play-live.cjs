// Start fair-play-preview.py before running this test.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const { api, origin, json, post, snapshot } = require("./progression-live.cjs");

const locked = "/api/v1/locked";
const wanted = api + "/wanted";
const standings = api + "/standings";
const board = origin + "/kn1ghts/#board";
const staff = origin + "/kn1ghts/admin";

const standingsTable = (page) => page.locator("[data-standings-table] table");
const nativeTable = (page) => page.locator("[data-native-standings] table");
const posters = (page) => page.locator("[data-wanted-posters] .kn-poster");
const review = (page) => page.locator("[data-fair-play-review]");
const appeals = (page) => page.locator("[data-team-appeals]");
const standingsControl = (page) => page.locator("[data-staff-standings]");

async function signIn(page, name, participant = false) {
  await page.goto(origin + "/login");
  await page.locator("input[name=name]").fill(name);
  await page.locator("input[name=password]").fill("training-only");
  await page.keyboard.press("Enter");
  await page.waitForURL((url) => url.pathname !== "/login");
  if (
    participant &&
    (await json(page, api + "/bootstrap")).viewer.rules_required
  ) {
    await page.getByRole("button", { name: "Skip introduction" }).click();
    await page.getByRole("button", { name: "I accept" }).click();
    await page.getByRole("heading", { name: "Detective room" }).waitFor();
  }
}

async function expectTable(table, items) {
  await table.waitFor();
  const actual = await table
    .locator("tbody tr")
    .evaluateAll((rows) =>
      rows.map((row) => [...row.cells].map((cell) => cell.textContent)),
    );
  assert.deepEqual(
    actual,
    items.map((item) => [String(item.rank), item.name, String(item.score)]),
  );
}

async function compareModes(page, width, state) {
  await page.goto(origin + "/kn1ghts/#room");
  await page.locator("dialog[data-onboarding]").waitFor({ state: "hidden" });
  if (width === 375 && state === "live") {
    await page.route(
      "**" + standings + "?*",
      async (route) => {
        await new Promise((resolve) => setTimeout(resolve, 250));
        await route.abort();
      },
      { times: 1 },
    );
  }
  await page.getByRole("link", { name: "Standings", exact: true }).focus();
  await page.keyboard.press("Enter");
  const standingsPanel = page.locator("[data-standings-table]");
  if (width === 375 && state === "live") {
    await standingsPanel.getByText("Loading…").waitFor();
    await standingsPanel.getByRole("button", { name: "Retry" }).click();
  }
  const label = { live: "Live standings", final: "Final standings" }[state];
  await standingsPanel.getByText(label, { exact: true }).waitFor();
  const first = await json(page, standings);
  assert.equal(first.state, state);
  await expectTable(standingsTable(page), first.items);
  assert.match(await standingsPanel.locator("time").textContent(), / IST$/);
  const second = await json(page, standings + "?cursor=" + first.next_cursor);
  await standingsPanel.getByRole("button", { name: "Load more" }).focus();
  await page.keyboard.press("Enter");
  await standingsPanel
    .getByText(first.items.length + second.items.length + " shown.")
    .waitFor();
  await expectTable(standingsTable(page), [...first.items, ...second.items]);
  await snapshot(page, "standings-" + state + "-" + width + ".png");
  await page.goto(origin + "/scoreboard");
  await expectTable(nativeTable(page), first.items);
  await page
    .locator("[data-native-standings]")
    .getByText(label, { exact: true })
    .waitFor();
  assert.equal(
    await page
      .locator("[data-native-standings]")
      .evaluate((node) => node.scrollWidth > node.clientWidth),
    false,
  );
  await snapshot(page, "native-standings-" + state + "-" + width + ".png");
}

async function propose(
  page,
  incident,
  kind,
  summary = "Reviewed training decision.",
) {
  const panel = review(page);
  if (
    await panel
      .getByRole("button", { name: "Load decision reviews" })
      .isVisible()
  ) {
    await panel.getByRole("button", { name: "Load decision reviews" }).click();
  }
  const disclosure = panel.locator("details").first();
  if (!(await disclosure.getAttribute("open"))) {
    if (!(await disclosure.evaluate((item) => item.open)))
      await disclosure.locator("summary").click();
  }
  await panel.getByLabel("Confirmed Locked incident ID").fill(String(incident));
  await panel.getByLabel("Competition rule").fill("Synthetic competition rule");
  await panel.getByLabel("Reviewed public summary").fill(summary);
  await panel
    .getByLabel("Decision description")
    .fill("Reviewed training consequence.");
  await panel.getByLabel("Proposed sanction").selectOption(kind);
  if (kind === "points") await panel.getByLabel("Points to deduct").fill("25");
  const result = page.waitForResponse((reply) =>
    reply.url().endsWith("/incidents/" + incident + "/decision"),
  );
  await panel.getByRole("button", { name: "Record private proposal" }).click();
  const response = await result;
  assert.equal(response.status(), 201);
  await panel.getByText(/Private proposal recorded/).waitFor();
  return (await response.json()).data.id;
}

async function openReview(page, id) {
  const panel = review(page);
  await panel.getByRole("button", { name: /decision reviews/ }).click();
  await panel
    .getByLabel("Decision review", { exact: true })
    .selectOption(String(id));
  return panel;
}

async function decision(page, id, action, resolution) {
  const panel = await openReview(page, id);
  await panel.getByLabel("Decision action").selectOption(action);
  if (resolution)
    await panel.getByLabel("Private review resolution").fill(resolution);
  page.once("dialog", (dialog) => dialog.accept());
  const wait = page.waitForResponse(
    (reply) =>
      reply.url().endsWith("/decisions/" + id) &&
      reply.request().method() === "PATCH",
  );
  await panel.getByRole("button", { name: "Confirm decision action" }).click();
  assert.equal((await wait).status(), 200);
  await panel
    .getByRole("status")
    .getByText(/confirmed\./)
    .waitFor();
}

async function appeal(page, id, loseResponse = false) {
  await page.goto(board);
  const panel = appeals(page);
  await panel.getByRole("button", { name: /your team’s records/ }).click();
  await panel
    .getByLabel("Your team’s eligible decision")
    .selectOption(String(id));
  assert.deepEqual(
    await panel
      .locator("select option")
      .evaluateAll((options) => options.map((option) => option.value)),
    [String(id)],
  );
  if (loseResponse) {
    await page.route(
      "**" + locked + "/records/" + id + "/appeal",
      async (route) => {
        assert.equal((await route.fetch()).status(), 201);
        await route.abort("connectionreset");
      },
      { times: 1 },
    );
  }
  await panel
    .getByLabel("Why should the decision be reviewed?")
    .fill("Please reconsider the synthetic decision.");
  await panel.getByRole("button", { name: "Submit appeal" }).click();
  await panel
    .getByRole("status")
    .getByText(/pending review/)
    .waitFor();
  assert.equal(
    await panel.getByRole("button", { name: "Submit appeal" }).isVisible(),
    false,
  );
}

async function transition(page, action, label) {
  const panel = standingsControl(page);
  const initial = panel.getByRole("button", { name: "Load staff standings" });
  if (await initial.isVisible()) await initial.click();
  await panel.getByLabel("Publication transition").selectOption(action);
  await panel
    .getByLabel("Publication reason")
    .fill("Verified synthetic standings.");
  page.once("dialog", (dialog) => dialog.accept());
  await panel
    .getByRole("button", { name: "Confirm standings transition" })
    .click();
  await panel.getByText(label + " confirmed.").waitFor();
}

async function lifecycle(browser, pages) {
  const page375 = pages.at(-1);
  const [owner, reviewer, affected, outside, publicPage] = await Promise.all(
    Array.from({ length: 5 }, () =>
      browser.newPage({
        viewport: { width: 1440, height: 900 },
        reducedMotion: "reduce",
      }),
    ),
  );
  try {
    await Promise.all([
      signIn(owner, "case-owner"),
      signIn(reviewer, "case-reviewer"),
      signIn(affected, "alpha-agent", true),
      signIn(outside, "bravo-agent", true),
    ]);
    await owner.goto(staff);
    await reviewer.goto(staff);
    const ownerNonce = await owner
      .locator("[data-wave-console]")
      .getAttribute("data-nonce");
    const outsideNonce = await outside
      .locator("[data-onboarding]")
      .getAttribute("data-nonce");
    const accepted = await json(owner, "/api/v1/teams/1/solves");
    assert.equal(accepted.length, 1);
    await publicPage.goto(origin + "/kn1ghts/#standings");
    const table = publicPage.locator("[data-standings-table]");
    await table.getByText("Alpha Bureau").waitFor();
    await post(
      owner,
      "/api/v1/awards",
      {
        name: "Late synthetic points",
        category: "Training",
        team_id: 2,
        value: 30,
      },
      ownerNonce,
    );
    await table.getByRole("button", { name: "Load more" }).click();
    await table
      .getByText("The list changed. Showing the refreshed first page.")
      .waitFor();
    const late = await json(publicPage, standings);
    assert.equal(late.items[0].name, "Bravo Bureau");
    await expectTable(standingsTable(publicPage), late.items);
    const freeze = await owner.request.patch(
      origin + "/api/v1/configs/freeze",
      {
        headers: { "CSRF-Token": ownerNonce },
        data: { value: Math.floor(Date.now() / 1000) - 60 },
      },
    );
    assert.equal(freeze.status(), 200);
    await table.getByRole("button", { name: "Refresh" }).click();
    await table.getByText("Frozen standings").waitFor();
    assert.equal(
      (await json(publicPage, standings)).items[0].name,
      "Alpha Bureau",
    );
    await snapshot(publicPage, "standings-freeze-1440.png");
    assert.equal(
      (await outside.request.get(origin + api + "/staff/standings")).status(),
      403,
    );
    assert.equal(
      (
        await outside.request.post(origin + api + "/staff/standings/command", {
          headers: { "CSRF-Token": outsideNonce },
          data: {
            action: "finalize",
            expected_version: 1,
            reason: "Denied test",
          },
        })
      ).status(),
      403,
    );
    assert.equal(
      (
        await outside.request.get(origin + locked + "/admin/incidents")
      ).status(),
      403,
    );

    const points = await propose(owner, 1, "points");
    assert.equal((await json(publicPage, wanted)).items.length, 0);
    const blocked = await openReview(owner, points);
    assert.equal(await blocked.getByLabel("Decision action").count(), 0);
    const selfPublished = await owner.request.patch(
      origin + locked + "/admin/decisions/" + points,
      {
        headers: { "CSRF-Token": ownerNonce },
        data: { action: "publish" },
      },
    );
    assert.equal(selfPublished.status(), 409);
    await decision(reviewer, points, "publish");
    assert.equal(
      (await json(publicPage, wanted)).items.find((item) => item.id === points)
        .disqualified,
      false,
    );
    const scores = await json(publicPage, standings);
    assert.equal(scores.items[0].name, "Bravo Bureau");
    assert.deepEqual(scores.items[1], {
      name: "Alpha Bureau",
      rank: 2,
      score: 75,
    });
    const neutral = await propose(
      owner,
      2,
      "none",
      "Reviewed disclosure only.",
    );
    await decision(reviewer, neutral, "publish");
    await page375.goto(board);
    await posters(page375)
      .filter({ hasText: "Reviewed disclosure only." })
      .waitFor();
    assert.equal(
      await posters(page375)
        .filter({ hasText: "Alpha Bureau" })
        .getAttribute("data-poster-state"),
      "upheld",
    );
    const forbidden = await outside.request.post(
      origin + locked + "/records/" + points + "/appeal",
      {
        headers: { "CSRF-Token": outsideNonce },
        data: { statement: "This belongs to another team." },
      },
    );
    assert.equal(forbidden.status(), 404);
    await appeal(affected, points, true);
    await page375
      .locator("[data-wanted-posters]")
      .getByRole("button", { name: "Refresh" })
      .click();
    await posters(page375)
      .filter({ hasText: "Alpha Bureau" })
      .getByText("Pending review", { exact: true })
      .waitFor();
    await snapshot(page375, "wanted-pending-375.png");
    await decision(
      owner,
      points,
      "propose_overturn",
      "Synthetic review found a false positive.",
    );
    assert.equal(
      await (await openReview(owner, points))
        .locator("option[value=overturn]")
        .count(),
      0,
    );
    await decision(reviewer, points, "overturn");
    const restored = await json(publicPage, standings);
    assert.deepEqual(restored.items[0], {
      name: "Alpha Bureau",
      rank: 1,
      score: 100,
    });
    assert.deepEqual(await json(owner, "/api/v1/teams/1/solves"), accepted);

    await appeal(outside, neutral);
    await decision(
      reviewer,
      neutral,
      "uphold",
      "The independently reviewed decision stands.",
    );
    const dq = await propose(
      owner,
      3,
      "disqualify",
      "Reviewed disqualification decision.",
    );
    await decision(reviewer, dq, "publish");
    const disclosure = await json(publicPage, wanted);
    const row = disclosure.items.find((item) => item.id === dq);
    assert.equal(row.status, "upheld");
    assert.equal(row.disqualified, true);
    await page375
      .locator("[data-wanted-posters]")
      .getByRole("button", { name: "Refresh" })
      .click();
    await posters(page375)
      .filter({ hasText: "Disqualification upheld" })
      .waitFor();
    assert.equal(
      await posters(page375)
        .filter({ hasText: "Reviewed disclosure only." })
        .getAttribute("data-poster-state"),
      "upheld",
    );
    await posters(page375)
      .filter({ hasText: "Alpha Bureau" })
      .getByText("Correction")
      .waitFor();
    for (const secret of [
      "PRIVATE EVIDENCE",
      "192.0.2.123",
      "synthetic-private-solve",
      "alpha@example.test",
    ]) {
      assert.equal(JSON.stringify(disclosure).includes(secret), false);
      assert.equal(
        await page375
          .locator("body")
          .innerText()
          .then((text) => text.includes(secret)),
        false,
      );
    }
    for (const page of pages) {
      await page.goto(board);
      const card = posters(page).filter({ hasText: row.summary });
      await card.getByText("Disqualification upheld").waitFor();
      assert.equal(
        await card.getAttribute("data-poster-state"),
        "disqualified",
      );
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      await snapshot(
        page,
        "wanted-reviewed-" + page.viewportSize().width + ".png",
      );
    }
    await appeal(outside, dq);
    await posters(outside)
      .filter({ hasText: row.summary })
      .getByText("Pending review", { exact: true })
      .waitFor();
    await decision(
      owner,
      dq,
      "propose_overturn",
      "Synthetic follow-up cleared the team.",
    );
    await decision(reviewer, dq, "overturn");
    await page375.reload();
    await posters(page375)
      .filter({ hasText: row.summary })
      .getByText("Correction", { exact: true })
      .waitFor();
    const corrected = (await json(publicPage, wanted)).items.find(
      (item) => item.id === dq,
    );
    assert.equal(corrected.disqualified, false);
    const reconciled = await json(publicPage, standings);
    assert.deepEqual(reconciled.items, restored.items);
    await page375.goto(origin + "/scoreboard");
    await expectTable(nativeTable(page375), reconciled.items);
    await snapshot(page375, "native-restored-375.png");
    await transition(reviewer, "unfreeze", "Standings released");
    assert.equal((await json(publicPage, standings)).state, "released");
    await transition(reviewer, "finalize", "Final standings");
    assert.equal((await json(publicPage, standings)).frozen, true);
    console.log(
      "Reviewed publication, independent approval, lost-response appeal recovery, upheld appeal, false-positive reversal, preserved solve, freeze, release and finalization passed.",
    );
  } finally {
    await Promise.all(
      [owner, reviewer, affected, outside, publicPage].map((page) =>
        page.close(),
      ),
    );
  }
}

async function main() {
  const browser = await chromium.launch({
    executablePath: process.env.KN1GHTS_CHROMIUM || undefined,
  });
  try {
    const widths = [1440, 768, 375];
    const session = await browser.newPage();
    await signIn(session, "alpha-agent", true);
    const storageState = await session.context().storageState();
    await session.close();
    const pages = await Promise.all(
      widths.map((width) =>
        browser.newPage({
          viewport: { width, height: 900 },
          reducedMotion: "reduce",
          storageState,
        }),
      ),
    );
    const errors = [];
    for (const page of pages)
      page.on("pageerror", (error) => errors.push(error.message));
    for (let index = 0; index < widths.length; index++)
      await compareModes(pages[index], widths[index], "live");
    await lifecycle(browser, pages);
    for (let index = 0; index < widths.length; index++)
      await compareModes(pages[index], widths[index], "final");
    assert.deepEqual(errors, []);
    console.log(
      "1440, 768 and 375 px: native/immersive ranking parity, paginated rank order and keyboard controls passed.",
    );
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
