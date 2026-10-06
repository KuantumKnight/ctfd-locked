(() => {
  const root = window.init.urlRoot + "/api/v1/locked/admin";
  let timeline = [],
    editing = false;
  const dirty = new Set();
  let offset = 0;
  const status = document.getElementById("locked-admin-status");
  async function api(path, method = "GET", data = {}) {
    const response = await fetch(root + path, {
      method,
      headers: {
        "Content-Type": "application/json",
        "CSRF-Token": window.init.csrfNonce,
      },
      ...(method === "GET" ? {} : { body: JSON.stringify(data) }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Request failed");
    return result.data;
  }
  function node(tag, text, className = "") {
    const n = document.createElement(tag);
    n.textContent = text;
    n.className = className;
    return n;
  }
  function button(text, action, refreshAfter = true) {
    const className = "btn btn-sm btn-outline-primary mr-2 mb-2";
    const b = node("button", text, className);
    b.type = "button";
    b.addEventListener("click", async () => {
      b.disabled = true;
      try {
        await action();
        if (refreshAfter) {
          dirty.clear();
          status.textContent = "Saved.";
          await refresh();
        }
      } catch (error) {
        status.textContent = error.message;
      } finally {
        b.disabled = false;
      }
    });
    return b;
  }
  function field(label, value = "", maxLength = 2000) {
    const wrap = document.createElement("label");
    wrap.className = "d-block";
    wrap.append(node("span", label));
    const input = document.createElement("textarea");
    input.className = "form-control mb-2";
    input.value = value;
    input.maxLength = maxLength;
    input.rows = 2;
    input.addEventListener("focus", () => {
      editing = true;
    });
    input.addEventListener("blur", () => {
      editing = false;
    });
    input.addEventListener("input", () => {
      dirty.add(input);
    });
    wrap.append(input);
    return { wrap, input };
  }
  async function showEvidence(ids) {
    timeline = await api("/timeline?ids=" + ids.join(","));
    document.getElementById("locked-timeline").textContent = JSON.stringify(
      timeline,
      null,
      2,
    );
  }
  async function refresh() {
    const team = document.getElementById("locked-filter-team").value;
    const state = document.getElementById("locked-filter-status").value;
    const [incidents, decisions, health] = await Promise.all([
      api(
        `/incidents?team_id=${encodeURIComponent(team)}&status=${encodeURIComponent(state)}&offset=${offset}&limit=50`,
      ),
      api("/decisions"),
      api("/health"),
    ]);
    document.getElementById("locked-previous").disabled = offset === 0;
    document.getElementById("locked-next").disabled = incidents.length < 50;
    document.getElementById("locked-count").textContent = incidents.filter(
      (x) => ["open", "acknowledged", "investigating"].includes(x.status),
    ).length;
    const healthBox = document.getElementById("locked-health");
    healthBox.replaceChildren();
    const freshness = (data) =>
      data?.at
        ? `${Math.round((Date.now() - new Date(data.at.endsWith("Z") ? data.at : data.at + "Z")) / 1000)}s ago`
        : "no heartbeat";
    healthBox.append(
      node(
        "p",
        `Runner: ${freshness(health.runner)} · Worker: ${freshness(health.worker)} · Pending jobs: ${health.pending_jobs} · Failed jobs: ${health.failed_jobs.length}`,
      ),
    );
    for (const r of health.restrictions)
      healthBox.append(
        button(
          `Release team ${r.team_id} (until ${new Date(r.until).toLocaleTimeString()})`,
          () => api(`/teams/${r.team_id}/release`, "POST"),
        ),
      );
    for (const job of health.failed_jobs) {
      healthBox.append(
        node("p", `Job ${job.id} · ${job.kind} · ${job.error}`, "text-danger"),
      );
      healthBox.append(
        button(`Retry job ${job.id}`, () =>
          api(`/jobs/${job.id}/retry`, "POST"),
        ),
      );
    }
    for (const delivery of health.deliveries || [])
      healthBox.append(
        node(
          "p",
          `Notification ${delivery.id}: ${delivery.status} · ${delivery.attempts} attempts${delivery.error ? " · " + delivery.error : ""}`,
          "small text-muted",
        ),
      );
    const list = document.getElementById("locked-incidents");
    list.replaceChildren();
    if (!incidents.length) list.append(node("p", "No matching incidents."));
    for (const row of incidents) {
      const card = node("article", "", "border rounded p-3 mb-3");
      card.append(
        node(
          "h3",
          `#${row.id} · ${row.team} · ${row.category.replaceAll("_", " ")}`,
          "h5",
        ),
      );
      card.append(
        node(
          "p",
          `${row.severity} severity · ${row.confidence} · ${row.status} · ${row.created_at}`,
          "text-muted",
        ),
      );
      card.append(node("p", row.explanation));
      card.append(node("p", row.alternative, "text-muted"));
      card.append(
        node("p", "Actions: " + (row.actions || []).join("; "), "small"),
      );
      if (row.telemetry)
        card.append(
          node(
            "p",
            `Telemetry: ${row.telemetry.observed_events} milestone events · ${row.telemetry.coverage}`,
            "small text-muted",
          ),
        );
      const notes = field("Private review notes", row.notes, 5000);
      card.append(notes.wrap);
      card.append(
        button(
          "View supporting events",
          () => showEvidence(row.evidence),
          false,
        ),
      );
      for (const action of [
        "acknowledged",
        "investigating",
        "dismissed",
        "confirmed",
      ])
        if (action !== "confirmed" || row.team_id > 0)
          card.append(
            button(action === "confirmed" ? "Confirm violation" : action, () =>
              api(`/incidents/${row.id}`, "PATCH", {
                status: action,
                notes: notes.input.value,
              }),
            ),
          );
      if (row.status === "confirmed" && row.team_id > 0 && !row.decision_id) {
        const rule = field("Competition rule violated"),
          summary = field(
            "Public evidence summary (no flags or personal details)",
          ),
          penalty = field("Decision / penalty", "No score adjustment", 500);
        card.append(rule.wrap, summary.wrap, penalty.wrap);
        card.append(
          button("Record unpublished decision", () =>
            api(`/incidents/${row.id}/decision`, "POST", {
              rule: rule.input.value,
              summary: summary.input.value,
              penalty: penalty.input.value,
            }),
          ),
        );
      }
      list.append(card);
    }
    const box = document.getElementById("locked-decisions");
    box.replaceChildren();
    for (const row of decisions) {
      const card = node("article", "", "border rounded p-3 mb-3");
      card.append(
        node(
          "h3",
          `Decision ${row.id} · Team ${row.team_id} · ${row.published ? "Published" : "Private"} · ${row.appeal_status}`,
          "h5",
        ),
      );
      const rule = field("Rule", row.rule),
        summary = field("Public summary", row.summary),
        penalty = field("Penalty", row.penalty, 500);
      card.append(rule.wrap, summary.wrap, penalty.wrap);
      card.append(
        button("Save correction", () =>
          api(`/decisions/${row.id}`, "PATCH", {
            action: "edit",
            rule: rule.input.value,
            summary: summary.input.value,
            penalty: penalty.input.value,
          }),
        ),
      );
      if (!row.overturned)
        card.append(
          button(
            row.published ? "Unpublish" : "Publish on Fair Play Record",
            () =>
              api(`/decisions/${row.id}`, "PATCH", {
                action: row.published ? "unpublish" : "publish",
              }),
          ),
        );
      if (row.appeal) card.append(node("p", `Private appeal: ${row.appeal}`));
      if (!row.overturned) {
        const resolution = field("Review resolution");
        card.append(resolution.wrap);
        card.append(
          button("Overturn and unpublish", () =>
            api(`/decisions/${row.id}`, "PATCH", {
              action: "overturn",
              resolution: resolution.input.value,
            }),
          ),
        );
        if (row.appeal_status === "under_appeal")
          card.append(
            button("Uphold after appeal", () =>
              api(`/decisions/${row.id}`, "PATCH", {
                action: "uphold",
                resolution: resolution.input.value,
              }),
            ),
          );
      }
      box.append(card);
    }
  }
  document
    .getElementById("locked-filters")
    .addEventListener("submit", (event) => {
      event.preventDefault();
      offset = 0;
      refresh().catch((e) => (status.textContent = e.message));
    });
  for (const [id, step] of [
    ["locked-previous", -50],
    ["locked-next", 50],
  ])
    document.getElementById(id).addEventListener("click", () => {
      offset = Math.max(0, offset + step);
      refresh().catch((e) => (status.textContent = e.message));
    });
  document
    .getElementById("locked-timeline-filter")
    .addEventListener("submit", async (event) => {
      event.preventDefault();
      try {
        timeline = await api(
          `/timeline?team_id=${document.getElementById("locked-timeline-team").value}&challenge_id=${document.getElementById("locked-timeline-challenge").value}`,
        );
        document.getElementById("locked-timeline").textContent = JSON.stringify(
          timeline,
          null,
          2,
        );
      } catch (error) {
        status.textContent = error.message;
      }
    });
  document.getElementById("locked-export").addEventListener("click", () => {
    const link = document.createElement("a");
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(timeline, null, 2)], {
        type: "application/json",
      }),
    );
    link.href = url;
    link.download = "locked-evidence.json";
    link.click();
    URL.revokeObjectURL(url);
  });
  document
    .getElementById("locked-settings")
    .addEventListener("submit", async (event) => {
      event.preventDefault();
      const data = {
        webhook_format: document.getElementById("locked-webhook-format").value,
      };
      const url = document.getElementById("locked-webhook").value;
      if (url) data.webhook_url = url;
      for (const key of [
        "retention_days",
        "timing_window_minutes",
        "timing_gap_seconds",
        "timing_challenges",
      ])
        data[key] = Number(document.getElementById("locked-" + key).value);
      try {
        await api("/settings", "PATCH", data);
        document.getElementById("locked-webhook").value = "";
        status.textContent = "Settings saved.";
      } catch (error) {
        status.textContent = error.message;
      }
    });
  document.getElementById("locked-test-webhook").addEventListener("click", () =>
    api("/webhook/test", "POST")
      .then(() => (status.textContent = "Test notification queued."))
      .catch((e) => (status.textContent = e.message)),
  );
  document
    .getElementById("locked-disable-webhook")
    .addEventListener("click", () =>
      api("/settings", "PATCH", { webhook_url: "" })
        .then(() => (status.textContent = "Webhook disabled."))
        .catch((e) => (status.textContent = e.message)),
    );
  api("/settings")
    .then((data) => {
      for (const key of [
        "retention_days",
        "timing_window_minutes",
        "timing_gap_seconds",
        "timing_challenges",
      ])
        if (data[key])
          document.getElementById("locked-" + key).value = data[key];
      document.getElementById("locked-webhook-format").value =
        data.webhook_format || "generic";
    })
    .catch((e) => (status.textContent = e.message));
  refresh().catch((e) => (status.textContent = e.message));
  setInterval(() => {
    if (!editing && !dirty.size)
      refresh().catch((e) => (status.textContent = e.message));
  }, 10000);
})();
