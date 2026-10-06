(async () => {
  const form = document.getElementById("locked-appeal");
  if (!form) return;
  const root = window.init.urlRoot;
  const response = await fetch(root + "/api/v1/locked/records/mine");
  if (!response.ok) {
    form.hidden = true;
    return;
  }
  const records = (await response.json()).data;
  const select = document.getElementById("locked-decision-id");
  for (const row of records.filter((r) => r.appeal_status === "none")) {
    const option = document.createElement("option");
    option.value = row.id;
    option.textContent = `Decision ${row.id} · ${row.category.replaceAll("_", " ")}`;
    select.append(option);
  }
  if (!select.options.length) {
    form.hidden = true;
    return;
  }
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = form.querySelector("button");
    button.disabled = true;
    try {
      const reply = await fetch(
        root + `/api/v1/locked/records/${select.value}/appeal`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "CSRF-Token": window.init.csrfNonce,
          },
          body: JSON.stringify({
            statement: document.getElementById("locked-appeal-statement").value,
          }),
        },
      );
      const result = await reply.json();
      if (!reply.ok) throw new Error(result.error || "Appeal failed");
      location.reload();
    } catch (error) {
      document.getElementById("locked-public-status").textContent =
        error.message;
    } finally {
      button.disabled = false;
    }
  });
})();
