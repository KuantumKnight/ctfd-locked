const { chromium } = require("playwright");

// Keep the disposable Linux stack independent of third-party network availability.
const launch = chromium.launch.bind(chromium);
chromium.launch = async (options) => {
  const browser = await launch({ ...options, args: [...(options.args || []), "--ignore-certificate-errors-spki-list=" + process.env.KN_FIXTURE_CERT_SPKI] });
  const newPage = browser.newPage.bind(browser);
  browser.newPage = async (pageOptions) => {
    const page = await newPage(pageOptions);
    await page.context().route("**/*", (route) => {
      const host = new URL(route.request().url()).hostname;
      if (host === "localhost" || /^i[0-9]+\.challenges\.localhost$/.test(host)) {
        return route.continue();
      }
      return route.abort();
    });
    page.on("response", (response) => {
      const path = new URL(response.url()).pathname;
      if (path.startsWith("/teams/") || path === "/challenges")
        console.log("Native rehearsal", response.request().method(), path, response.status());
    });
    const goto = page.goto.bind(page);
    page.goto = (url, options) =>
      goto(url, { waitUntil: "domcontentloaded", ...options });
    const waitForURL = page.waitForURL.bind(page);
    page.waitForURL = (url, options) =>
      waitForURL(url, { waitUntil: "domcontentloaded", ...options });
    return page;
  };
  return browser;
};
