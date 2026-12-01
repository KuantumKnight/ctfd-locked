const assert = require("node:assert/strict");
const { execFileSync, spawn } = require("node:child_process");
const { randomUUID } = require("node:crypto");
const net = require("node:net");
const { setTimeout: sleep } = require("node:timers/promises");
const { chromium } = require("playwright");
const { origin, api, setup, enroll, json, post } = require("../tests/kn1ghts/ui/progression-live.cjs");

const compose = ["compose", "--env-file", ".env.locked", "-f", "compose.locked.yml", "--profile", "runner"];
const endpoint = (id) => "/api/v1/locked/challenges/" + id + "/instance";
const ticket = (id) => "/api/v1/locked/instances/" + id + "/ticket";

function docker(args, options) {
  return execFileSync("docker", args, { encoding: "utf8", ...options }).trim();
}

async function waitFor(read, condition) {
  const deadline = Date.now() + 100000;
  do {
    const item = await read();
    if (condition(item)) return item;
    await sleep(500);
  } while (Date.now() < deadline);
  throw new Error("Linux lifecycle condition timed out");
}

function resourcesGone(id) {
  const labels = ["--filter", "label=ctfd.locked=true", "--filter", "label=ctfd.instance=" + id];
  return !docker(["container", "ls", "-aq", ...labels]) && !docker(["network", "ls", "-q", ...labels]);
}

async function nonce(page) {
  await page.goto(origin + "/settings");
  return page.evaluate(() => window.init.csrfNonce);
}

async function createMission(staff, csrf, protocol) {
  const ids = [];
  const name = "Linux fixture " + protocol;
  for (let stage = 1; stage <= 5; stage++) {
    ids.push((await post(staff, "/api/v1/challenges", {
      name: stage === 1 ? name : name + " stage " + stage,
      description: "Disposable Linux test.", category: "Integration", value: 20,
      state: "visible", type: "locked",
      manifest: { template: protocol + "-example", protocol },
    }, csrf)).id);
  }
  const slug = "linux-" + protocol;
  const wave = await post(staff, api + "/staff/missions", {
    slug, title: name,
    stages: ids.map((challenge_id, index) => ({ ordinal: index + 1, challenge_id })),
  }, csrf);
  const wavePath = api + "/staff/waves/" + wave.wave_id + "/command";
  const state = await post(staff, wavePath, {
    action: "publish", expected_version: wave.version, command_key: randomUUID(),
    reason: "Disposable integration.",
  }, csrf);
  return { slug, name, id: ids[0], wavePath, version: state.version };
}

async function open(page, mission) {
  await page.goto(origin + "/kn1ghts/#missions/" + mission.slug);
  await page.getByRole("button", { name: /Stage 1 · (Available|Completed)/ }).click();
  await page.getByRole("heading", { name: mission.name }).waitFor();
}

async function start(page, mission) {
  await open(page, mission);
  await page.getByRole("button", { name: "Start instance" }).click();
  await page.getByText("Private instance running.", { exact: true }).waitFor();
  return json(page, endpoint(mission.id));
}

async function dialCli(grant, token) {
  const host = new URL(grant.gateway).hostname;
  assert(/^i[1-9][0-9]*\.challenges\.localhost$/.test(host));
  execFileSync("sudo", ["tee", "-a", "/etc/hosts"], { input: "127.0.0.1 " + host + "\n", stdio: ["pipe", "ignore", "inherit"] });
  const cli = spawn("/tmp/kn-cli/bin/python", ["-m", "runner.cli", "--platform", origin,
    "--gateway", grant.gateway, "--instance", String(grant.instance_id),
    "--ca", "deploy/secrets/dev.crt", "--port", "13379"], { stdio: ["pipe", "ignore", "ignore"] });
  cli.stdin.end(token + "\n");
  try {
    const body = await waitFor(() => new Promise((resolve) => {
      const socket = net.connect(13379, "127.0.0.1");
      const chunks = [];
      socket.setTimeout(12000, () => socket.destroy());
      socket.on("data", (chunk) => chunks.push(chunk));
      socket.on("close", () => resolve(Buffer.concat(chunks).toString()));
      socket.on("error", () => resolve(""));
    }), (text) => text.includes("\n") && text.includes('"payload"'));
    const records = JSON.parse(body.slice(body.indexOf("\n") + 1));
    const flags = records.map((row) => Buffer.from(row.payload, "base64").toString())
      .filter((value) => value.startsWith("CTF{"));
    assert.equal(flags.length, 1);
    return flags[0];
  } finally {
    cli.kill();
  }
}

async function main() {
  const flags = ["--host-resolver-rules=MAP *.challenges.localhost 127.0.0.1"];
  if (process.env.KN_FIXTURE_CERT_SPKI) {
    flags.push("--ignore-certificate-errors-spki-list=" + process.env.KN_FIXTURE_CERT_SPKI);
  }
  const browser = await chromium.launch({ executablePath: process.env.KN1GHTS_CHROMIUM, args: flags });
  try {
    const password = await setup(browser);
    const staff = await browser.newPage();
    await staff.goto(origin + "/login");
    await staff.locator("[name=name]").fill("preview-admin");
    await staff.locator("[name=password]").fill(password);
    await staff.keyboard.press("Enter");
    await staff.waitForURL((url) => url.pathname !== "/login");
    const staffCsrf = await nonce(staff);
    const web = await createMission(staff, staffCsrf, "web");
    const tcp = await createMission(staff, staffCsrf, "tcp");
    const first = await browser.newPage();
    const other = await browser.newPage();
    first.setDefaultTimeout(90000);
    other.setDefaultTimeout(90000);
    await enroll(first, "linux-alpha", password, false);
    await enroll(other, "linux-beta", password, false);
    const firstCsrf = await nonce(first);
    const otherCsrf = await nonce(other);
    const [instance, separate] = await Promise.all([start(first, web), start(other, web)]);
    assert.notEqual(instance.id, separate.id);
    const wrong = await other.request.post(origin + ticket(instance.id), { data: {}, headers: { "CSRF-Token": otherCsrf } });
    assert.equal(wrong.status(), 404);
    console.log("Browser provisioned separate live web instances for two teams and rejected cross-team tickets.");

    const popupReady = first.context().waitForEvent("page");
    await first.getByRole("button", { name: "Connect to web instance" }).click();
    const popup = await popupReady;
    const evidence = popup.getByRole("link", { name: "Download evidence" });
    await evidence.waitFor();
    const evidenceUrl = new URL(await evidence.getAttribute("href"), popup.url()).href;
    const valid = await popup.request.get(evidenceUrl);
    assert.equal(valid.status(), 200);
    await post(staff, web.wavePath, {
      action: "withdraw", expected_version: web.version, command_key: randomUUID(),
      reason: "Exercise gateway revocation.",
    }, staffCsrf);
    const stale = await popup.request.get(evidenceUrl);
    assert([401, 403, 404].includes(stale.status()));
    await waitFor(() => resourcesGone(instance.id) && resourcesGone(separate.id), Boolean);
    await popup.close();
    console.log("An already-open browser gateway lost access after withdrawal and both Docker containers and networks were removed.");

    const tcpInstance = await start(first, tcp);
    await first.getByRole("button", { name: "Show TCP instructions" }).click();
    const grant = await post(first, ticket(tcpInstance.id), {}, firstCsrf);
    const personal = await post(first, "/api/v1/tokens", { description: "Disposable TCP rehearsal" }, firstCsrf);
    const flag = await dialCli(grant, personal.value);
    await first.getByLabel("Flag", { exact: true }).fill(flag);
    const attempted = first.waitForResponse((response) => new URL(response.url()).pathname.endsWith("/attempt"));
    await first.getByRole("button", { name: "Submit flag" }).click();
    assert.equal((await (await attempted).json()).data.status, "correct");
    console.log("The existing runner CLI retrieved team TCP evidence and the browser accepted its personalized flag.");

    docker([...compose, "stop", "ctfd"]);
    try {
      await first.getByRole("button", { name: "Refresh resources" }).click();
      await first.getByText("Some resource statuses could not be checked. Refresh to try again.").waitFor();
      assert(await first.getByRole("button", { name: "Show TCP instructions" }).isHidden());
    } finally {
      docker([...compose, "start", "ctfd"]);
    }
    await waitFor(() => first.request.get(origin + "/api/v1/kn1ghts/bootstrap"), (response) => response.ok());
    await first.getByRole("button", { name: "Refresh resources" }).click();
    await first.getByText("Private instance running.", { exact: true }).waitFor();
    console.log("Browser cleared stale controls during a real platform outage and recovered on refresh.");

    docker([...compose, "exec", "-T", "ctfd", "flask", "shell"], {
      input: "from CTFd.models import db\nfrom CTFd.plugins.locked.models import Instance, utcnow\nrow = db.session.get(Instance, " + tcpInstance.id + ")\nrow.expires_at = utcnow()\ndb.session.commit()\n",
    });
    await waitFor(() => json(first, endpoint(tcp.id)), (row) => row.status === "expired");
    await first.getByRole("button", { name: "Refresh resources" }).click();
    await first.getByText("Instance lease expired. Start a fresh instance when ready.").waitFor();
    assert(resourcesGone(tcpInstance.id));
    console.log("Forcing the synthetic lease clock to expiry produced the expired browser state and removed Docker resources.");
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  const headline = (error.message || "").split("\n")[0];
  const frames = (error.stack || "").split("\n").filter((line) => line.trimStart().startsWith("at "));
  console.error(headline, "\n" + frames.join("\n"));
  process.exitCode = 1;
});
