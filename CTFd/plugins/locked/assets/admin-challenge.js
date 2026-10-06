CTFd.plugin.run(() => {
  document.addEventListener("click", async (event) => {
    if (event.target.id !== "locked-publish-revision") return;
    const button = event.target;
    const status = document.getElementById("locked-revision-result");
    try {
      const manifest = JSON.parse(
        document.getElementById("locked-manifest").value,
      );
      if (
        !window.confirm(
          "Publish a new revision? Existing instances will stop and teams must retrieve the new content.",
        )
      )
        return;
      button.disabled = true;
      const response = await fetch(
        `${window.init.urlRoot}/api/v1/locked/admin/challenges/${button.dataset.challenge}/revision`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "CSRF-Token": window.init.csrfNonce,
          },
          body: JSON.stringify({ manifest, confirm: true }),
        },
      );
      const result = await response.json();
      if (!response.ok)
        throw new Error(result.error || "Revision publication failed");
      status.textContent = `Revision ${result.data.revision} published. Reload this page before further edits.`;
    } catch (error) {
      status.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
});
