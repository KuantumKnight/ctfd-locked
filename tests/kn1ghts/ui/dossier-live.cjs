// Run against a fresh disposable loopback fixture with EPIC-06 projections.
const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");
const { chromium } = require("playwright");
const {
  origin,
  api,
  snapshot,
  json,
  post,
  setup,
  enroll,
} = require("./progression-live.cjs");

const png =
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j37kAAAAASUVORK5CYII=";

async function draftCase(staff, password, suffix) {
  await staff.goto(origin + "/login");
  await staff.locator("input[name=name]").fill("preview-admin");
  await staff.locator("input[name=password]").fill(password);
  await staff.keyboard.press("Enter");
  await staff.waitForURL((url) => url.pathname !== "/login");
  await staff.goto(origin + "/kn1ghts/admin");
  const nonce = await staff
    .locator("[data-wave-console]")
    .getAttribute("data-nonce");
  const stages = [];
  for (let ordinal = 1; ordinal <= 5; ordinal++) {
    const { id } = await post(
      staff,
      "/api/v1/challenges",
      {
        name: "Archive verification " + suffix + " stage " + ordinal,
        description: "Synthetic dossier acceptance.",
        category: "Training",
        value: 100,
        state: "visible",
        type: "standard",
      },
      nonce,
    );
    stages.push({ ordinal, challenge_id: id });
  }
  const flag = "training-" + randomUUID();
  await post(
    staff,
    "/api/v1/flags",
    {
      challenge_id: stages[0].challenge_id,
      type: "static",
      content: flag,
      data: "",
    },
    nonce,
  );
  const slug = "archive-" + suffix;
  const draft = await post(
    staff,
    api + "/staff/missions",
    {
      slug,
      title: "Archive dossier",
      sections: [
        {
          heading: "Initial briefing",
          body: "Inspect the authorized case stages.",
        },
        {
          heading: "Recovered transcript",
          body: "New material is available to this team.",
          release: { stage: 2, state: "available" },
          assets: [
            {
              kind: "illustration",
              label: "Training scan",
              filename: "scan.png",
              media_type: "image/png",
              content_base64: png,
            },
            {
              kind: "attachment",
              label: "Training transcript",
              filename: "training.txt",
              media_type: "application/octet-stream",
              content_base64: Buffer.from(
                "Synthetic approved attachment.",
              ).toString("base64"),
            },
          ],
        },
      ],
      stages,
    },
    nonce,
  );
  await post(
    staff,
    api + "/staff/waves/" + draft.wave_id + "/command",
    {
      action: "publish",
      expected_version: draft.version,
      command_key: randomUUID(),
      reason: "Projection verification",
    },
    nonce,
  );
  return { slug, stages, flag };
}

async function run() {
  const browser = await chromium.launch({
    executablePath: process.env.KN1GHTS_CHROMIUM || undefined,
  });
  try {
    const password = await setup(browser);
    for (const width of [1440, 768, 375]) {
      const options = { viewport: { width, height: 900 } };
      const [staff, eligible, waiting] = await Promise.all(
        Array.from({ length: 3 }, () => browser.newPage(options)),
      );
      for (const page of [staff, eligible, waiting])
        page.setDefaultTimeout(15000);
      const suffix = randomUUID().slice(0, 8);
      const { slug, stages, flag } = await draftCase(staff, password, suffix);
      await enroll(eligible, "ready-" + suffix, password, false);
      await enroll(waiting, "waiting-" + suffix, password, false);
      const mission = api + "/missions/" + slug;
      const destination = origin + "/kn1ghts/#missions/" + slug;
      await waiting.goto(destination + "/stage/" + stages[1].challenge_id);
      await waiting.getByText("This stage is unavailable.").waitFor();
      assert.equal(await waiting.getByText("Recovered transcript").count(), 0);
      assert.equal((await json(waiting, mission)).assets, undefined);
      await eligible.goto(destination + "/stage/" + stages[0].challenge_id);
      await eligible
        .getByRole("heading", { name: /Archive verification/ })
        .waitFor();
      assert.equal(await eligible.getByText("Recovered transcript").count(), 0);
      await eligible.getByLabel("Flag", { exact: true }).fill(flag);
      await eligible.keyboard.press("Enter");
      await eligible
        .getByRole("heading", { name: "Recovered transcript" })
        .waitFor();
      await eligible
        .getByRole("button", { name: "Stage 2 · Available" })
        .waitFor();
      const projected = await json(eligible, mission);
      assert.equal(projected.sections.length, 2);
      assert.equal(projected.assets.length, 2);
      const scan = projected.assets.find(
        (asset) => asset.kind === "illustration",
      );
      const transcript = projected.assets.find(
        (asset) => asset.kind === "attachment",
      );
      const illustration = eligible.locator(".case-illustration img");
      await illustration.scrollIntoViewIfNeeded();
      await illustration.evaluate((image) => image.decode());
      assert.equal(
        (await waiting.request.get(origin + scan.url)).status(),
        404,
      );
      assert.equal(
        (await waiting.request.get(origin + transcript.url)).status(),
        404,
      );
      const download = eligible.waitForEvent("download");
      await eligible.getByRole("link", { name: "Training transcript" }).click();
      const file = await download;
      assert.equal(file.suggestedFilename(), "training.txt");
      const parts = [];
      for await (const part of await file.createReadStream()) parts.push(part);
      assert.equal(
        Buffer.concat(parts).toString(),
        "Synthetic approved attachment.",
      );
      await eligible.evaluate(() => scrollTo(0, 0));
      await snapshot(eligible, "live-dossier-" + width + ".png");
      console.log(
        width +
          " px: real progression exposed the scoped section, illustration and attachment to only the eligible team",
      );
      await Promise.all([staff.close(), eligible.close(), waiting.close()]);
    }
  } finally {
    await browser.close();
  }
}
run().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
