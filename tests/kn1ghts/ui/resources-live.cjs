// Use a fresh, disposable loopback stack. With KN1GHTS_ARTIFACTS_ONLY=1,
// exercise live artifact parity without requiring a private runner. With
// KN1GHTS_QUEUE_ONLY=1, also check the real platform's pending instance state.
const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const { createHash, randomUUID } = require("node:crypto");
const path = require("node:path");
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

const artifactsOnly = process.env.KN1GHTS_ARTIFACTS_ONLY === "1";
const queuedOnly = process.env.KN1GHTS_QUEUE_ONLY === "1";
assert(
  !(artifactsOnly && queuedOnly),
  "Select only one limited fixture scenario",
);
const root = path.resolve(__dirname, "../../..");
const resource = (id, kind) => "/api/v1/locked/challenges/" + id + "/" + kind;
const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");

async function loginStaff(page, password) {
  await page.goto(origin + "/login");
  await page.locator("input[name=name]").fill("preview-admin");
  await page.locator("input[name=password]").fill(password);
  await page.keyboard.press("Enter");
  await page.waitForURL((url) => url.pathname !== "/login");
  await page.goto(origin + "/kn1ghts/admin");
  return page.locator("[data-wave-console]").getAttribute("data-nonce");
}

async function createMission(page, nonce, suffix) {
  const ids = [];
  const name = "Training evidence " + suffix;
  const manifest = { generator: "forensic-v1" };
  if (!artifactsOnly)
    Object.assign(manifest, { template: "web-example", protocol: "web" });
  for (let ordinal = 1; ordinal <= 5; ordinal++) {
    const { id } = await post(
      page,
      "/api/v1/challenges",
      {
        name:
          ordinal === 1
            ? name
            : "Training later stage " + ordinal + " " + suffix,
        description: "Synthetic authorization exercise.",
        category: "Training",
        value: 100,
        state: "visible",
        type: "locked",
        manifest,
      },
      nonce,
    );
    ids.push(id);
  }

  const slug = "resources-" + suffix;
  const mission = await post(
    page,
    api + "/staff/missions",
    {
      slug,
      title: "Evidence dossier " + suffix,
      sections: [
        {
          heading: "Mission briefing",
          body: "Inspect the authorized team evidence.",
        },
      ],
      stages: ids.map((challenge_id, index) => ({
        ordinal: index + 1,
        challenge_id,
      })),
    },
    nonce,
  );
  const wave = await post(
    page,
    api + "/staff/waves/" + mission.wave_id + "/command",
    {
      action: "publish",
      expected_version: mission.version,
      command_key: randomUUID(),
      reason: "Disposable resource acceptance",
    },
    nonce,
  );
  return {
    slug,
    name,
    id: ids[0],
    future: ids[1],
    waveId: mission.wave_id,
    version: wave.version,
  };
}

async function openDossier(page, mission) {
  await page.goto(origin + "/kn1ghts/#missions/" + mission.slug);
  await page
    .getByRole("button", { name: /Stage 1 · (Available|Completed)/ })
    .focus();
  await page.keyboard.press("Enter");
  await page.getByRole("heading", { name: mission.name }).waitFor();
}

async function download(page, locate) {
  const pending = page.waitForEvent("download");
  await locate.click();
  const file = await pending;
  const parts = [];
  for await (const part of await file.createReadStream()) parts.push(part);
  const bytes = Buffer.concat(parts);
  assert(bytes.length > 0);
  return bytes;
}

async function switchToNative(page, mission) {
  await page.getByRole("link", { name: "Mode", exact: true }).click();
  await page
    .getByRole("button", { name: "Use native CTFd", exact: true })
    .click();
  await page.waitForURL((url) => url.pathname === "/challenges");
  await page.getByRole("button", { name: new RegExp(mission.name) }).click();
  await page.locator("#locked-panel").waitFor();
}

async function immerseAgain(page) {
  await page.goto(origin + "/kn1ghts/#mode");
  await page.getByRole("button", { name: "Use detective room" }).click();
  await page.getByRole("heading", { name: "Detective room" }).waitFor();
}

function solveSyntheticRecords(evidence) {
  const result = spawnSync(
    process.env.KN1GHTS_PYTHON || "python3",
    [
      "-c",
      "import json,sys; from scripts.locked_stack_smoke import solve_records; sys.stdout.write(solve_records(json.load(sys.stdin)))",
    ],
    { cwd: root, input: evidence, encoding: "utf8" },
  );
  assert.equal(result.status, 0, "Synthetic evidence decoder failed");
  assert(result.stdout.trim(), "Synthetic evidence did not contain a solution");
  return result.stdout.trim();
}

async function connectAndSolve(page, mission, width) {
  const created = page.context().waitForEvent("page");
  await page
    .getByRole("button", { name: "Open instance", exact: true })
    .click();
  const instance = await created;
  try {
    const evidence = instance.getByRole("link", { name: "Download evidence" });
    await evidence.waitFor();
    const href = await evidence.getAttribute("href");
    const response = await instance.request.get(
      new URL(href, instance.url()).href,
    );
    assert.equal(response.status(), 200, "Authorized gateway evidence");
    const solution = solveSyntheticRecords(await response.body());
    await snapshot(page, "native-instance-" + width + ".png");
    await page.locator("#challenge-input").fill(solution);
    const attempted = page.waitForResponse(
      (reply) => new URL(reply.url()).pathname === "/api/v1/challenges/attempt",
    );
    await page.locator("#challenge-submit").click();
    assert.equal((await (await attempted).json()).data.status, "correct");
    const dossier = await json(page, api + "/missions/" + mission.slug);
    assert.equal(dossier.stages[0].state, "solved");
  } finally {
    await instance.close();
  }
}

async function main() {
  const browser = await chromium.launch({
    executablePath: process.env.KN1GHTS_CHROMIUM || undefined,
    ...(process.env.KN1GHTS_GATEWAY_LOOPBACK === "1" && {
      args: ["--host-resolver-rules=MAP *.challenges.localhost 127.0.0.1"],
    }),
  });
  try {
    const password = await setup(browser);
    for (const width of [1440, 375]) {
      const options = {
        viewport: { width, height: 900 },
        reducedMotion: width === 375 ? "reduce" : "no-preference",
      };
      const [staff, agent, teammate, other] = await Promise.all(
        Array.from({ length: 4 }, () => browser.newPage(options)),
      );
      for (const page of [staff, agent, teammate, other])
        page.setDefaultTimeout(40000);
      const suffix = randomUUID().slice(0, 8);
      const nonce = await loginStaff(staff, password);
      const mission = await createMission(staff, nonce, suffix);
      await enroll(agent, "archive-a-" + suffix, password, false);
      await enroll(teammate, "archive-a-" + suffix, password, true);
      await enroll(other, "archive-b-" + suffix, password, false);
      const reads = [];
      agent.on("request", (entry) => {
        const pathname = new URL(entry.url()).pathname;
        if (pathname.startsWith("/api/v1/locked/")) reads.push(pathname);
      });
      await agent.goto(origin + "/kn1ghts/#missions/" + mission.slug);
      await agent
        .getByRole("button", { name: "Stage 1 · Available" })
        .waitFor();
      assert.deepEqual(reads, []);
      await openDossier(agent, mission);
      await agent.getByRole("button", { name: "Request evidence" }).click();
      const first = await download(
        agent,
        agent.getByRole("button", { name: "Download evidence", exact: true }),
      );
      await agent.evaluate(() => scrollTo(0, 0));
      await snapshot(agent, "immersive-evidence-" + width + ".png");
      assert.equal(
        (
          await agent.request.get(origin + api + "/stages/" + mission.future)
        ).status(),
        404,
      );
      assert.equal(
        (
          await agent.request.get(origin + resource(mission.future, "artifact"))
        ).status(),
        404,
      );
      assert.equal(
        (
          await agent.request.get(origin + resource(mission.future, "instance"))
        ).status(),
        404,
      );

      await openDossier(teammate, mission);
      const shared = await download(
        teammate,
        teammate.getByRole("button", {
          name: "Download evidence",
          exact: true,
        }),
      );
      assert.equal(hash(shared), hash(first));
      await openDossier(other, mission);
      await other.getByRole("button", { name: "Request evidence" }).click();
      const separate = await download(
        other,
        other.getByRole("button", { name: "Download evidence", exact: true }),
      );
      assert.notEqual(hash(separate), hash(first));
      const firstRecord = await json(agent, resource(mission.id, "artifact"));
      assert.equal(
        (
          await other.request.get(new URL(firstRecord.download, origin).href)
        ).status(),
        404,
      );

      let instance;
      if (!artifactsOnly) {
        await agent
          .getByRole("button", { name: "Start instance", exact: true })
          .click();
        await agent
          .getByText(
            queuedOnly
              ? "Instance provisioning queued…"
              : "Private instance running.",
          )
          .waitFor();
        instance = await json(agent, resource(mission.id, "instance"));
        const teammateInstance = await json(
          teammate,
          resource(mission.id, "instance"),
        );
        assert.equal(teammateInstance.id, instance.id);
        assert.equal(teammateInstance.generation, instance.generation);
      }

      await switchToNative(agent, mission);
      const native = await download(
        agent,
        agent.getByRole("link", { name: "Download your team's file" }),
      );
      assert.equal(hash(native), hash(first));
      await snapshot(agent, "native-evidence-" + width + ".png");
      if (!artifactsOnly) {
        const updated = await json(agent, resource(mission.id, "instance"));
        assert.equal(updated.id, instance.id);
        assert.equal(updated.generation, instance.generation);
      }
      if (queuedOnly) {
        await agent
          .locator("#locked-status")
          .filter({ hasText: "Private instance: queued" })
          .waitFor();
        await snapshot(agent, "native-queued-" + width + ".png");
      } else if (!artifactsOnly) {
        await connectAndSolve(agent, mission, width);
        await agent
          .getByRole("button", { name: "Stop instance", exact: true })
          .click();
        await agent
          .locator("#locked-status")
          .filter({ hasText: /Private instance: (stopping|stopped)/ })
          .waitFor();
        assert(
          ["stopping", "stopped"].includes(
            (await json(teammate, resource(mission.id, "instance"))).status,
          ),
        );
      }

      await immerseAgain(agent);
      await openDossier(agent, mission);
      await post(
        staff,
        api + "/staff/waves/" + mission.waveId + "/command",
        {
          action: "withdraw",
          expected_version: mission.version,
          command_key: randomUUID(),
          reason: "End disposable rehearsal",
        },
        nonce,
      );
      await agent.getByRole("button", { name: "Refresh resources" }).click();
      await agent.getByText("This evidence is no longer available.").waitFor();
      if (!artifactsOnly) {
        await agent
          .getByText("This instance is no longer available.")
          .waitFor();
        assert.equal(
          (
            await agent.request.get(origin + resource(mission.id, "instance"))
          ).status(),
          404,
        );
      }
      assert.equal(
        (
          await agent.request.get(new URL(firstRecord.download, origin).href)
        ).status(),
        404,
      );
      assert.equal(
        await agent
          .getByRole("button", { name: "Download evidence", exact: true })
          .count(),
        0,
      );
      console.log(
        width +
          " px: live artifact bytes match across modes and teammates, differ across teams, and are denied after withdrawal" +
          (queuedOnly
            ? "; the real queued instance survived the mode switch (runner not exercised)."
            : artifactsOnly
              ? " (runner not exercised)."
              : "; instance survived the switch, and native gateway connect, solve and stop passed."),
      );
      await Promise.all([
        staff.close(),
        agent.close(),
        teammate.close(),
        other.close(),
      ]);
    }
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
