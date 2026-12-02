// Synthetic projections for UI tests. This helper is never served by the app.
const { execFileSync } = require("node:child_process");
const path = require("node:path");
const origin = "https://kn1ghts.test";
const entry = origin + "/kn1ghts/";
const assets = path.resolve(__dirname, "../../../CTFd/plugins/kn1ghts/static");
const screenshotDir = process.env.KN1GHTS_SCREENSHOTS;

function render(template) {
  const output = execFileSync(
    process.env.KN1GHTS_PYTHON || "python3",
    [path.join(__dirname, "auth-preview.py"), template],
    { encoding: "utf8" },
  );
  return output.slice(output.indexOf("<!doctype html>"));
}

function success(route, data) {
  return route.fulfill({ json: { success: true, data } });
}

function failure(route, status, code, message) {
  return route.fulfill({
    status,
    json: { success: false, error: { code, message, request_id: "fixture" } },
  });
}

async function mockPage(page, markup, api) {
  await page.route(origin + "/**", (route) => {
    const { pathname, searchParams } = new URL(route.request().url());
    if (pathname.startsWith("/kn1ghts/static/")) {
      const asset = pathname.slice("/kn1ghts/static/".length);
      const mime = {
        ".svg": "image/svg+xml",
        ".css": "text/css",
        ".js": "application/javascript",
      };
      return route.fulfill({
        path: path.join(assets, asset),
        contentType: mime[path.extname(asset)],
      });
    }
    if (pathname === "/api/v1/kn1ghts/bootstrap") {
      return success(route, {
        event: {
          name: "Synthetic event",
          start_at: "2026-12-27T03:30:00Z",
          server_now: "2026-12-26T03:30:00Z",
          state: "upcoming",
        },
      });
    }
    if (pathname === "/api/v1/kn1ghts/announcements") {
      return success(route, { items: [], unread_count: 0, next_cursor: null });
    }
    if (pathname.startsWith("/api/v1/kn1ghts/")) {
      return api(
        route,
        pathname.slice("/api/v1/kn1ghts/".length),
        searchParams,
      );
    }
    return route.fulfill({ body: markup, contentType: "text/html" });
  });
}

async function screenshot(page, name) {
  if (screenshotDir)
    await page.screenshot({
      path: path.join(screenshotDir, name),
      fullPage: true,
      animations: "disabled",
    });
}

module.exports = {
  origin,
  entry,
  render,
  success,
  failure,
  mockPage,
  screenshot,
};
