// Run against a fresh loopback locked_serve.py --kn1ghts-fixture process.
const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");
const path = require("node:path");
const { launch } = require("./browser.cjs");

const origin = process.env.KN1GHTS_ORIGIN || "http://127.0.0.1:8000";
const api = "/api/v1/kn1ghts";
assert(
  ["127.0.0.1", "localhost"].includes(new URL(origin).hostname),
  "Use a loopback fixture",
);
const captures = process.env.KN1GHTS_SCREENSHOTS;

async function snapshot(page, name) {
  if (captures)
    await page.screenshot({
      path: path.join(captures, name),
      fullPage: true,
      animations: "disabled",
    });
}

async function json(page, url) {
  const response = await page.request.get(origin + url);
  assert.equal(response.status(), 200, url);
  return (await response.json()).data;
}

async function post(page, url, data, nonce) {
  const response = await page.request.post(origin + url, {
    headers: { "CSRF-Token": nonce },
    data,
  });
  assert(response.ok(), url + " returned HTTP " + response.status());
  return (await response.json()).data;
}

async function setup(
  browser,
  { eventName = "KN1GHTS progression fixture" } = {},
) {
  const page = await browser.newPage();
  await page.goto(origin + "/setup");
  assert.equal(new URL(page.url()).pathname, "/setup", "Use a fresh fixture");
  const password = randomUUID();
  const nonce = await page.locator("input[name=nonce]").inputValue();
  const result = await page.request.post(origin + "/setup", {
    multipart: {
      ctf_name: eventName,
      ctf_description: "Synthetic acceptance",
      user_mode: "teams",
      name: "preview-admin",
      email: "preview-admin@example.test",
      password,
      nonce,
    },
    maxRedirects: 0,
  });
  assert.equal(result.status(), 302);
  await page.close();
  return password;
}

async function createMission(page, password, suffix, { publish = true } = {}) {
  await page.goto(origin + "/login");
  await page.locator("input[name=name]").fill("preview-admin");
  await page.locator("input[name=password]").fill(password);
  await page.keyboard.press("Enter");
  await page.waitForURL((url) => url.pathname !== "/login");
  await page.goto(origin + "/kn1ghts/admin");
  const nonce = await page
    .locator("[data-wave-console]")
    .getAttribute("data-nonce");
  const stages = [];
  for (let ordinal = 1; ordinal <= 5; ordinal++) {
    const name = "Progression " + suffix + " stage " + ordinal;
    const value = 100 * ordinal;
    const record = await post(
      page,
      "/api/v1/challenges",
      {
        name,
        description: "Synthetic training challenge.",
        category: "Training",
        value,
        state: "visible",
        type: "standard",
      },
      nonce,
    );
    const flag = "training-" + randomUUID();
    await post(
      page,
      "/api/v1/flags",
      { challenge_id: record.id, type: "static", content: flag, data: "" },
      nonce,
    );
    stages.push({ ordinal, id: record.id, name, flag, value });
  }
  const slug = "progression-" + suffix;
  const mission = await post(
    page,
    api + "/staff/missions",
    {
      slug,
      title: "Progression dossier " + suffix,
      sections: [
        { heading: "Training brief", body: "Synthetic acceptance exercise." },
      ],
      stages: stages.map(({ ordinal, id }) => ({ ordinal, challenge_id: id })),
    },
    nonce,
  );
  if (publish)
    await post(
      page,
      api + "/staff/waves/" + mission.wave_id + "/command",
      {
        action: "publish",
        expected_version: mission.version,
        command_key: randomUUID(),
        reason: "Synthetic progression fixture",
      },
      nonce,
    );
  return { slug, stages, mission, nonce };
}

async function enroll(
  page,
  teamName,
  teamPassword,
  join,
  { introduction = false } = {},
) {
  const name = "agent-" + randomUUID().slice(0, 8);
  await page.goto(origin + "/register");
  await page.locator("input[name=name]").fill(name);
  await page.locator("input[name=email]").fill(name + "@example.test");
  await page.locator("input[name=password]").fill(randomUUID());
  await page.keyboard.press("Enter");
  if (introduction) {
    await page
      .locator("[data-director-line]")
      .filter({ hasText: "You're in." })
      .waitFor();
    for (let checkpoint = 1; checkpoint <= 5; checkpoint++) {
      await page.locator("[data-intro-next]:enabled").waitFor();
      await page.locator("[data-briefing-heading]").focus();
      const persisted = page.waitForResponse(
        (response) =>
          response.url().endsWith(api + "/intro") && response.status() === 200,
      );
      await page.keyboard.press("Enter");
      assert.equal(
        (await (await persisted).json()).data.checkpoint,
        checkpoint,
      );
    }
    await page.getByRole("button", { name: "Continue to rules" }).click();
  } else {
    await page.getByRole("button", { name: "Skip introduction" }).click();
  }
  await page.getByRole("button", { name: "I accept" }).click();
  await page.getByRole("heading", { name: "Detective room" }).waitFor();
  const route = join ? "/teams/join" : "/teams/new";
  await page.goto(origin + route);
  await page.locator("input[name=name]").fill(teamName);
  await page.locator("input[name=password]").fill(teamPassword);
  await page.keyboard.press("Enter");
  await page.waitForURL((url) => url.pathname !== route);
  assert.equal(
    (await json(page, api + "/bootstrap")).viewer.team_present,
    true,
  );
}

async function main() {
  const browser = await launch();
  try {
    const password = await setup(browser);
    for (const width of [1440, 375]) {
      const options = {
        viewport: { width, height: 900 },
        reducedMotion: width === 375 ? "reduce" : "no-preference",
      };
      const staff = await browser.newPage(options);
      const agent = await browser.newPage(options);
      const teammate = await browser.newPage(options);
      for (const page of [staff, agent, teammate])
        page.setDefaultTimeout(10000);
      const suffix = randomUUID().slice(0, 8);
      const { slug, stages } = await createMission(staff, password, suffix);
      const [first, second, third] = stages;
      const teamName = "agency-" + suffix,
        teamPassword = randomUUID();
      await enroll(agent, teamName, teamPassword, false);
      await enroll(teammate, teamName, teamPassword, true);
      const dossierURL = origin + "/kn1ghts/#missions/" + slug;
      const missionPath = api + "/missions/" + slug;
      await agent.goto(dossierURL);
      const stageReads = [];
      agent.on("request", (request) => {
        if (
          new URL(request.url()).pathname.startsWith(api + "/stages/") &&
          request.method() === "GET"
        ) {
          stageReads.push(new URL(request.url()).pathname);
        }
      });
      await agent.getByRole("button", { name: "Stage 1 · Available" }).focus();
      await agent.keyboard.press("Enter");
      await agent.getByRole("heading", { name: first.name }).waitFor();
      assert.equal(
        (
          await agent.request.get(origin + api + "/stages/" + second.id)
        ).status(),
        404,
      );
      assert.equal(
        (
          await agent.request.get(origin + "/api/v1/challenges/" + second.id)
        ).status(),
        404,
      );
      assert.deepEqual(stageReads, [api + "/stages/" + first.id]);
      await snapshot(agent, "immersive-" + width + ".png");

      let attempts = 0;
      agent.on("request", (request) => {
        if (
          request.method() === "POST" &&
          new URL(request.url()).pathname ===
            api + "/stages/" + first.id + "/attempt"
        )
          attempts++;
      });
      await agent.getByLabel("Flag", { exact: true }).fill(first.flag);
      await agent
        .getByRole("button", { name: "Submit flag" })
        .evaluate((button) => {
          button.click();
          button.click();
        });
      await agent
        .getByRole("button", { name: "Stage 2 · Available" })
        .waitFor();
      assert.equal(attempts, 1);
      await teammate.goto(dossierURL);
      await teammate
        .getByRole("button", { name: "Stage 1 · Completed" })
        .waitFor();
      await teammate
        .getByRole("button", { name: "Stage 2 · Available" })
        .waitFor();
      assert.equal(
        (
          await teammate.request.get(origin + api + "/stages/" + third.id)
        ).status(),
        404,
      );

      await agent.getByRole("link", { name: "Mode", exact: true }).click();
      await agent
        .getByRole("button", { name: "Use native CTFd", exact: true })
        .click();
      await agent.waitForURL((url) => url.pathname === "/challenges");
      const response = await json(agent, "/api/v1/challenges");
      assert(response.some(({ id }) => id === second.id));
      assert(!response.some(({ id }) => id === third.id));
      await agent
        .getByRole("button", { name: new RegExp(second.name) })
        .click();
      await agent.getByRole("heading", { name: second.name }).waitFor();
      await snapshot(agent, "native-" + width + ".png");
      await agent.locator("#challenge-input").fill(second.flag);
      const nativeResult = agent.waitForResponse(
        (result) =>
          new URL(result.url()).pathname === "/api/v1/challenges/attempt",
      );
      await agent.locator("#challenge-submit").click();
      const native = await (await nativeResult).json();
      assert.equal(native.data.status, "correct");

      for (const participant of [agent, teammate]) {
        const mission = await json(participant, missionPath);
        assert.deepEqual(
          mission.stages.map(({ ordinal, state }) => [ordinal, state]),
          [
            [1, "solved"],
            [2, "solved"],
            [3, "available"],
          ],
        );
        const board = await json(participant, "/api/v1/scoreboard");
        assert.equal(
          board.find(({ name }) => name === teamName)?.score,
          first.value + second.value,
        );
      }
      await agent.goto(origin + "/kn1ghts/#mode");
      await agent.getByRole("button", { name: "Use detective room" }).click();
      await agent.getByRole("heading", { name: "Detective room" }).waitFor();
      await agent.goto(dossierURL);
      await agent
        .getByRole("button", { name: "Stage 2 · Completed" })
        .waitFor();
      await snapshot(agent, "shared-progress-" + width + ".png");
      console.log(
        width +
          "px: immersive stage 1, native stage 2, one score per stage, teammate progression and switch-back passed",
      );
      await Promise.all([staff.close(), agent.close(), teammate.close()]);
    }
  } finally {
    await browser.close();
  }
}

module.exports = {
  origin,
  api,
  snapshot,
  json,
  post,
  setup,
  enroll,
  createMission,
};

if (require.main === module) {
  main().catch((error) => {
    console.error(error);
    process.exitCode = 1;
  });
}
