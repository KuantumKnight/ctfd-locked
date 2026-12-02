const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");
const {
  entry,
  render,
  success,
  failure,
  mockPage,
  screenshot,
} = require("./case-harness.cjs");

const folder = "archive-training";
const dossier = "#missions/" + folder;
const artwork = "/kn1ghts/static/assets/agency-room.svg";
const items = [
  { slug: folder, title: "The Archive Intercept", state: "released" },
  {
    slug: "sealed-file",
    title: "The Lantern File",
    state: "sealed",
    teaser: "A sealed file has arrived.",
  },
];

async function scenario(page, markup) {
  const observed = { stages: [], assets: [], failNextList: true };
  await mockPage(page, markup, async (route, endpoint) => {
    if (endpoint === "missions") {
      if (observed.failNextList) {
        observed.failNextList = false;
        await new Promise((resolve) => setTimeout(resolve, 450));
        return failure(route, 503, "unavailable", "Try again");
      }
      return success(route, { items });
    }
    if (endpoint === "missions/" + folder) {
      return success(route, {
        state: "released",
        revision: 3,
        sections: [
          {
            id: 1,
            heading: "Situation report",
            body: "A relay station stopped responding overnight. The archive holds the last authenticated transfer. Review the briefing, then inspect the available stage.",
            asset_ids: ["a7", "unsafe", "absent"],
          },
          {
            id: 2,
            heading: "Field instructions",
            body: "Confirm the origin of the transfer before opening another case. All work is recorded against your team.",
          },
        ],
        stages: [
          { ordinal: 1, state: "solved", challenge_ref: 71 },
          { ordinal: 2, state: "available", challenge_ref: 72 },
        ],
        assets: [
          {
            id: "a7",
            kind: "attachment",
            label: "Authorized evidence",
            url: "/api/v1/kn1ghts/assets/a7",
          },
          {
            id: "unsafe",
            kind: "attachment",
            label: "Unsafe link",
            url: "javascript:alert(1)",
          },
          {
            id: "orphan",
            kind: "attachment",
            label: "Unreferenced asset",
            url: "/api/v1/kn1ghts/assets/orphan",
          },
        ],
      });
    }
    if (endpoint.startsWith("stages/")) {
      observed.stages.push(endpoint);
      if (endpoint === "stages/72")
        return success(route, {
          challenge_id: 72,
          name: "Authorized stage file",
          description: "Read the available observation.",
          points: 80,
          hints: [],
          files: [],
        });
    }
    if (endpoint.startsWith("assets/")) observed.assets.push(endpoint);
    return failure(route, 404, "not_found", "Unavailable");
  });
  return observed;
}

async function visibleNavigation(page) {
  const stage = page.getByRole("heading", {
    name: "Detective room",
    exact: true,
  });
  await stage.waitFor();
  await stage.focus();
  for (const label of ["Dossier desk", "Spy phone", "Wanted board"]) {
    await page.keyboard.press("Tab");
    assert.equal(await page.locator(":focus").innerText(), label);
    const control = await page.locator(":focus").boundingBox();
    assert(
      control.width >= 44 && control.height >= 44,
      label + " touch target",
    );
  }
}

function luminance(color) {
  const rgb = color
    .match(/\d+(\.\d+)?/g)
    .slice(0, 3)
    .map((channel) => Number(channel) / 255)
    .map((channel) =>
      channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4,
    );
  return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2];
}

async function contrast(locator) {
  const [foreground, background] = await locator.evaluate((node) => {
    const style = getComputedStyle(node);
    return [style.color, style.backgroundColor];
  });
  const values = [luminance(foreground), luminance(background)].sort(
    (a, b) => b - a,
  );
  const measured = (values[0] + 0.05) / (values[1] + 0.05);
  assert(measured >= 4.5, "Text contrast " + measured.toFixed(2));
  return measured.toFixed(2);
}

async function main() {
  const markup = render("dossier");
  const browser = await chromium.launch({
    executablePath: process.env.KN1GHTS_CHROMIUM || undefined,
  });
  const sceneBytes = fs.statSync(
    path.resolve(
      __dirname,
      "../../../CTFd/plugins/kn1ghts/static/assets/agency-room.svg",
    ),
  ).size;
  assert(sceneBytes < 18000, "Room SVG exceeds 18 KB");
  try {
    for (const width of [1440, 768, 375]) {
      const page = await browser.newPage({
        viewport: { width, height: 900 },
        reducedMotion: width === 375 ? "reduce" : "no-preference",
      });
      page.setDefaultTimeout(6500);
      const errors = [];
      const landingRequests = [];
      page.on("pageerror", (error) => errors.push(error.message));
      page.on("request", (request) =>
        landingRequests.push(new URL(request.url()).pathname),
      );
      const model = await scenario(page, markup);
      await page.goto(entry);
      await page.getByRole("timer").waitFor();
      assert(!landingRequests.includes(artwork));
      assert(
        !landingRequests.some(
          (request) =>
            request.startsWith("/api/v1/kn1ghts/missions") ||
            request.startsWith("/api/v1/locked/") ||
            /\/(missions|challenge|resources|case-api)\.js$/.test(request),
        ),
      );
      const startupCount = new Set(landingRequests).size;
      await page.getByRole("link", { name: "Preview detective room" }).click();
      await visibleNavigation(page);
      const art = page.locator("[data-scene-art]");
      await art.evaluate((image) => image.decode());
      const nav = await page
        .getByRole("navigation", { name: "Detective room" })
        .ariaSnapshot();
      assert.match(nav, /link "Missions"/);
      assert.match(nav, /link "Fair Play"/);
      const roomContrast = await contrast(
        page.getByRole("link", { name: "Dossier desk" }),
      );
      const roomHash = new URL(page.url()).hash;
      await page.keyboard.press("ArrowLeft");
      assert.equal(new URL(page.url()).hash, roomHash);
      await page.evaluate(() => scrollTo(0, 0));
      await screenshot(page, "after-room-" + width + ".png");

      await page.getByRole("link", { name: "Dossier desk" }).click();
      await page.getByText("Loading case files…").waitFor();
      await page.getByText(/Case files could not be loaded/).waitFor();
      await page.getByRole("button", { name: "Refresh files" }).click();
      const index = page.getByRole("link", { name: /The Archive Intercept/ });
      await index.focus();
      await page.keyboard.press("Enter");
      await page.getByRole("heading", { name: "Situation report" }).waitFor();
      await page.getByText("1 stage completed.").waitFor();
      assert.equal(
        await page.getByRole("link", { name: "Unsafe link" }).count(),
        0,
      );
      assert.equal(
        await page.getByRole("link", { name: "Unreferenced asset" }).count(),
        0,
      );
      assert.equal(model.assets.length, 0);
      assert.equal(model.stages.length, 0);
      await page.evaluate(() => scrollTo(0, 0));
      await screenshot(page, "after-dossier-" + width + ".png");

      const stage = page.getByRole("button", { name: "Stage 2 · Available" });
      await stage.focus();
      await page.keyboard.press("Enter");
      await page
        .getByRole("heading", { name: "Authorized stage file" })
        .waitFor();
      assert.equal(new URL(page.url()).hash, dossier + "/stage/72");
      await page.goBack();
      await stage.waitFor();
      await page.waitForFunction(
        () => document.activeElement?.textContent === "Stage 2 · Available",
      );
      await page.goBack();
      await index.waitFor();
      await page.waitForFunction(() =>
        document.activeElement?.textContent.includes("The Archive Intercept"),
      );
      await page.goto(entry + dossier + "/stage/73");
      await page.getByText("This stage is unavailable.").waitFor();
      assert.deepEqual(model.stages, ["stages/72"]);
      if (width !== 375) {
        await page.setViewportSize({ width: width / 2, height: 450 });
        assert(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
        );
        assert(
          await page
            .getByRole("button", { name: "Stage 2 · Available" })
            .isVisible(),
        );
        await page.setViewportSize({ width, height: 900 });
      }
      if (width === 375) {
        assert.equal(
          await page
            .locator("[data-case-paper]")
            .evaluate((node) => getComputedStyle(node).animationName),
          "none",
        );
      }
      assert.deepEqual(errors, []);
      await page.close();

      const fallback = await browser.newPage({
        viewport: { width, height: 900 },
      });
      await scenario(fallback, markup);
      await fallback.route("**" + artwork, (route) => route.abort());
      await fallback.goto(entry + "#room");
      await fallback.locator("[data-art-failed]").waitFor();
      await visibleNavigation(fallback);
      await fallback.getByRole("link", { name: "Spy phone" }).click();
      await fallback.getByRole("heading", { name: "Spy phone" }).waitFor();
      await fallback.close();
      console.log(
        width +
          " px: keyboard, accessible navigation, 44 px targets, missing art, slow/error recovery, Back/deep links, no prefetch and layout passed; hotspot contrast " +
          roomContrast +
          ":1; " +
          startupCount +
          " unique signed-in landing requests; room SVG " +
          sceneBytes +
          " bytes",
      );
    }
  } finally {
    await browser.close();
  }
}
main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
