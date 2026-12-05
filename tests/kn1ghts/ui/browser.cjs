const assert = require("node:assert/strict");
const { chromium, firefox } = require("playwright");

async function launch(options = {}) {
  const engine = process.env.KN1GHTS_BROWSER || "chromium";
  assert(
    ["chromium", "firefox"].includes(engine),
    "Choose chromium or firefox",
  );
  if (engine === "firefox") return firefox.launch();
  return chromium.launch({
    executablePath: process.env.KN1GHTS_CHROMIUM || undefined,
    ...options,
  });
}

module.exports = { launch };
