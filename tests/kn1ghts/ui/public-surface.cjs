const assert = require("node:assert/strict");

// Capture the participant's delivered documents and executable assets. Write
// requests are outside this check because they may contain the player's input.
function watchPublicSurface(page, origin) {
  const reads = [];
  page.on("response", (response) => {
    const request = response.request();
    if (
      new URL(response.url()).origin === origin &&
      request.method() === "GET" &&
      ["document", "fetch", "xhr", "script", "stylesheet"].includes(
        request.resourceType(),
      ) &&
      response.ok()
    )
      reads.push(response.text().catch(() => ""));
  });
  return async function assertAbsent(markers) {
    const storage = await page.evaluate(async () => ({
      local: { ...localStorage },
      session: { ...sessionStorage },
      databases:
        typeof indexedDB.databases === "function"
          ? await indexedDB.databases()
          : [],
      caches: await caches.keys(),
    }));
    const persisted = await page.context().storageState();
    const sources = [
      ...(await Promise.all(reads)),
      await page.content(),
      JSON.stringify(storage),
      JSON.stringify(persisted),
    ];
    for (const [label, marker] of Object.entries(markers)) {
      assert(
        marker && !sources.some((body) => body.includes(marker)),
        "Private " + label + " appeared in a participant browser surface",
      );
    }
    assert.deepEqual(
      storage.databases,
      [],
      "No IndexedDB is needed for the participant",
    );
    assert.deepEqual(
      storage.caches,
      [],
      "No Cache Storage is needed for the participant",
    );
    return reads.length;
  };
}

module.exports = { watchPublicSurface };
