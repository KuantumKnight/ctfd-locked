const assert = require("node:assert/strict");
const { launch } = require("./browser.cjs");
const {
  api,
  origin,
  enroll,
  json,
  post,
  setup,
  snapshot,
  createMission,
} = require("./progression-live.cjs");

const name =
  "KN1GHTS Bureau of Confidential Investigations and Special Operations";
const longTeam = "CounterintelligenceDivision".repeat(3);
const widths = [320, 375, 768, 1024, 1440, 1920];
const engine = process.env.KN1GHTS_BROWSER || "chromium";

async function assertFits(page, target) {
  const clipped = await target.evaluate((element) => {
    const rect = element.getBoundingClientRect();
    return (
      rect.left < -1 ||
      rect.right > innerWidth + 1 ||
      (element.clientWidth && element.scrollWidth > element.clientWidth + 1)
    );
  });
  assert(
    !clipped,
    "Horizontal clipping at " + page.viewportSize().width + " on " + page.url(),
  );
}

async function contrast(link) {
  return link.evaluate((element) => {
    const channels = (value) => value.match(/[\d.]+/g).map(Number);
    const background = channels(
      getComputedStyle(element.closest("nav")).backgroundColor,
    );
    const foreground = channels(getComputedStyle(element).color);
    const opacity = foreground[3] ?? 1;
    const composite = background
      .slice(0, 3)
      .map(
        (channel, index) => channel + (foreground[index] - channel) * opacity,
      );
    function luminance(rgb) {
      const linear = rgb.slice(0, 3).map((value) => {
        const normalized = value / 255;
        return normalized <= 0.04045
          ? normalized / 12.92
          : ((normalized + 0.055) / 1.055) ** 2.4;
      });
      return linear[0] * 0.2126 + linear[1] * 0.7152 + linear[2] * 0.0722;
    }
    const values = [luminance(background), luminance(composite)];
    return (Math.max(...values) + 0.05) / (Math.min(...values) + 0.05);
  });
}

async function checkNavbar(page, width, suffix) {
  const nav = page.locator(".kn-native-navbar");
  const toggle = nav.getByRole("button", { name: "Toggle navigation" });
  const links = nav.locator("#base-navbars");
  await nav.locator(".navbar-brand").waitFor();
  assert.equal((await nav.locator(".navbar-brand").textContent()).trim(), name);
  await assertFits(page, nav);
  const compact = width < 1400;
  if (compact) {
    await links.waitFor({ state: "hidden" });
    await toggle.focus();
    await page.keyboard.press("Enter");
    await links.waitFor();
    assert.equal(await toggle.getAttribute("aria-expanded"), "true");
  } else await toggle.waitFor({ state: "hidden" });

  for (const label of [
    "Challenges",
    "Scoreboard",
    "Team",
    "Notifications",
    "Logout",
  ]) {
    const link = links.getByRole("link", { name: label, exact: true });
    await link.waitFor();
    // Scroll the open compact menu normally on short screens.
    await link.scrollIntoViewIfNeeded();
    await assertFits(page, link);
  }
  const language = links.getByRole("button", { name: "Change language" });
  const ratio = await contrast(
    links.getByRole("link", { name: "Challenges", exact: true }),
  );
  assert(ratio >= 4.5, "Native link contrast on the navbar");
  await language.focus();
  await page.keyboard.press("Enter");
  await links.locator(".dropdown-menu.show").waitFor();
  await page.keyboard.press("Escape");
  await links.locator(".dropdown-menu.show").waitFor({ state: "hidden" });
  const theme = links.getByRole("button", { name: "Toggle theme" });
  const before = await page.locator("html").getAttribute("data-bs-theme");
  await theme.focus();
  await page.keyboard.press("Enter");
  await page.waitForFunction(
    (previous) => document.documentElement.dataset.bsTheme !== previous,
    before,
  );
  await page.keyboard.press("Enter");
  await page.waitForFunction(
    (previous) => document.documentElement.dataset.bsTheme === previous,
    before,
  );
  if (compact) {
    const challenges = links.getByRole("link", {
      name: "Challenges",
      exact: true,
    });
    await challenges.focus();
    await snapshot(page, engine + "-native-menu-" + suffix + ".png");
    await page.keyboard.press("Escape");
    await links.waitFor({ state: "hidden" });
    assert(
      await toggle.evaluate((button) => button === document.activeElement),
    );
  }

  const table = page.locator("[data-native-standings] table");
  await table.getByText(longTeam, { exact: true }).waitFor();
  await assertFits(page, table);
  for (const label of ["Rank", "Score"]) {
    assert.equal(
      await table
        .getByRole("columnheader", { name: label })
        .evaluate((node) => getComputedStyle(node).whiteSpace),
      "nowrap",
    );
  }
  await snapshot(page, engine + "-native-scoreboard-" + suffix + ".png");
  return ratio;
}

async function checkAgency(page, staff, width, slug) {
  const shell = origin + "/kn1ghts/";
  for (const [route, heading] of [
    ["landing", "KN1GHTS"],
    ["room", "Detective room"],
    ["missions/" + slug, "Dossier desk"],
    ["phone/inbox", "Spy phone"],
    ["standings", "Standings"],
    ["board", "Wanted board"],
    ["mode", "Display mode"],
  ]) {
    await page.goto(shell + "#" + route);
    await page
      .getByRole("heading", { level: 1, name: heading, exact: true })
      .waitFor();
    if (route.startsWith("missions")) {
      await page.getByRole("button", { name: "Stage 2 · Available" }).click();
      await page.getByRole("button", { name: "Submit flag" }).waitFor();
      if (width === 320 || width === 1440)
        await snapshot(page, engine + "-dossier-" + width + ".png");
    }
    await assertFits(page, page.locator("body"));
  }
  await page.getByRole("button", { name: "Read event rules" }).focus();
  await page.keyboard.press("Enter");
  await page
    .getByRole("dialog")
    .getByRole("heading", { name: "Agency rules" })
    .waitFor();
  await page.locator("[data-rules-close]:enabled").waitFor();
  await page.keyboard.press("Escape");
  await page.getByRole("dialog").waitFor({ state: "hidden" });
  await page.waitForFunction(() =>
    document.activeElement?.hasAttribute("data-rules-open"),
  );

  await staff.setViewportSize({ width, height: 820 });
  await staff.goto(origin + "/kn1ghts/admin");
  for (const heading of [
    "Wave control",
    "Mission review",
    "Agency announcements",
    "Fair Play review",
    "Standings publication",
  ]) {
    await staff.getByRole("heading", { name: heading, exact: true }).waitFor();
  }
  await assertFits(staff, staff.locator("body"));
  if (width === 320 || width === 1440)
    await snapshot(staff, engine + "-staff-" + width + ".png");
}

async function checkNativeTeams(context, width) {
  const page = await context.newPage();
  await page.goto(origin + "/team");
  const heading = page.locator("#team-id");
  await heading.waitFor();
  assert.equal((await heading.textContent()).trim(), longTeam);
  await assertFits(page, heading);
  await assertFits(page, page.locator("body"));
  await page.getByText("Solve history charts are unavailable.").waitFor();
  const teamId = await heading.getAttribute("team-id");
  if (width === 320) await snapshot(page, engine + "-native-team-320.png");

  const directory = await context.newPage();
  await directory.goto(origin + "/teams");
  const search = directory.getByRole("button", {
    name: "Search for matching teams",
  });
  await search.waitFor();
  await assertFits(directory, directory.locator("main table"));
  if (width === 320) {
    await directory.locator('input[name="q"]').fill("Counterintelligence");
    await search.focus();
    await directory.keyboard.press("Enter");
    await directory.waitForURL((url) => url.searchParams.has("q"));
    await assertFits(directory, directory.locator("main table"));
    await snapshot(directory, engine + "-native-teams-320.png");
  }
  await directory
    .locator('main table a[href$="/teams/' + teamId + '"]')
    .click();
  const publicHeading = directory.locator("#team-id");
  await publicHeading.waitFor();
  await directory.waitForFunction(
    () =>
      getComputedStyle(document.querySelector("#team-id")).overflowWrap ===
      "anywhere",
  );
  assert.equal((await publicHeading.textContent()).trim(), longTeam);
  await assertFits(directory, publicHeading);
  await assertFits(directory, directory.locator("body"));
  await directory.getByText("Solve history charts are unavailable.").waitFor();

  const profile = await context.newPage();
  await profile.goto(origin + "/user");
  await profile.getByText("Solve history charts are unavailable.").waitFor();
}

async function main() {
  const browser = await launch();
  try {
    const password = await setup(browser, { eventName: name });
    const staff = await browser.newPage();
    assert.equal(
      (await staff.request.get(origin + "/__completion_fixture/open")).status(),
      200,
    );
    const { slug, stages } = await createMission(staff, password, "native-nav");
    const agent = await browser.newPage();
    await enroll(agent, longTeam, "synthetic-team-pass", false);
    await agent.goto(origin + "/kn1ghts/#room");
    const nonce = await agent
      .locator("[data-onboarding]")
      .getAttribute("data-nonce");
    await post(
      agent,
      "/api/v1/challenges/attempt",
      {
        challenge_id: stages[0].id,
        submission: stages[0].flag,
      },
      nonce,
    );
    assert.equal(
      (await json(agent, api + "/standings")).items[0].name,
      longTeam,
    );
    const storageState = await agent.context().storageState();
    const navigation = [];
    const ratios = [];
    const aggregateErrors = [];
    for (const width of widths) {
      const page = await browser.newPage({
        viewport: { width, height: 820 },
        storageState,
        reducedMotion: "reduce",
      });
      const errors = [];
      const recordError = (error) => errors.push(error.message);
      page.on("pageerror", recordError);
      await page.goto(origin + "/scoreboard");
      ratios.push(await checkNavbar(page, width, width));
      navigation.push(
        await page.evaluate(() =>
          Math.round(
            performance.getEntriesByType("navigation")[0].responseStart,
          ),
        ),
      );
      const profiles = await browser.newContext({
        viewport: { width, height: 820 },
        storageState,
        reducedMotion: "reduce",
      });
      const recordProfileError = (error) => {
        // The core profile modules initialize before the event plugin script.
        // Keep reporting their denied aggregate-history errors until the core
        // chart can be guarded before initialization.
        if (/this\.solves|reading '(data|map|count)'/.test(error.message))
          aggregateErrors.push(error.message);
        else recordError(error);
      };
      profiles.on("page", (tab) => tab.on("pageerror", recordProfileError));
      await checkNativeTeams(profiles, width);
      await profiles.close();
      await checkAgency(page, staff, width, slug);
      assert.deepEqual(errors, []);
      await page.close();
    }

    // 1536 physical px at 200% zoom reduces the layout to 768 CSS px.
    const zoom = await browser.newPage({
      viewport: { width: 768, height: 420 },
      deviceScaleFactor: 2,
      storageState,
      reducedMotion: "reduce",
    });
    await zoom.goto(origin + "/scoreboard");
    assert.equal(
      await zoom.evaluate(() => innerWidth * devicePixelRatio),
      1536,
    );
    await checkNavbar(zoom, 768, "200-percent-reflow");
    console.log(
      engine +
        ": six widths and 200% reflow, menu keyboard, Escape focus, theme, language, long event/team names. Native link contrast " +
        Math.min(...ratios).toFixed(2) +
        ":1 minimum. Loopback TTFB samples (ms): " +
        navigation.join(", "),
    );
    if (aggregateErrors.length)
      console.log(
        engine +
          ": " +
          aggregateErrors.length +
          " native profile chart exceptions from restricted aggregate history during initialization.",
      );
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
