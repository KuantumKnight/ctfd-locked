CTFd._internal.challenge.data = undefined;
CTFd._internal.challenge.renderer = null;
CTFd._internal.challenge.preRender = function () {};
CTFd._internal.challenge.render = null;
CTFd._internal.challenge.submit = function (preview) {
  const body = {
    challenge_id: parseInt(CTFd.lib.$("#challenge-id").val()),
    submission: CTFd.lib.$("#challenge-input").val(),
  };
  return CTFd.api.post_challenge_attempt(
    preview ? { preview: true } : {},
    body,
  );
};
function lockedMount(panel) {
  if (panel.dataset.lockedMounted) return;
  panel.dataset.lockedMounted = "1";
  const id = panel.dataset.challenge;
  const root = window.init.urlRoot;
  let busy = false;
  async function api(path, method = "GET", body = {}) {
    const response = await fetch(root + "/api/v1/locked" + path, {
      method,
      headers: {
        "Content-Type": "application/json",
        "CSRF-Token": window.init.csrfNonce,
      },
      ...(method === "GET" ? {} : { body: JSON.stringify(body) }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Resource request failed");
    return data.data;
  }
  function button(label, action) {
    const node = document.createElement("button");
    node.type = "button";
    node.className = "btn btn-outline-primary btn-sm";
    node.textContent = label;
    node.addEventListener("click", async () => {
      if (busy) return;
      busy = true;
      node.disabled = true;
      try {
        await action();
        await refresh();
      } catch (error) {
        document.getElementById("locked-status").textContent = error.message;
      } finally {
        busy = false;
        node.disabled = false;
      }
    });
    document.getElementById("locked-controls").append(node);
  }
  async function open(row) {
    const grant = await api(`/instances/${row.id}/ticket`, "POST");
    if (grant.protocol === "tcp") {
      document.getElementById("locked-connection").textContent =
        `Run the team tunnel: python -m runner.cli --platform ${location.origin}${root} --gateway ${grant.gateway} --instance ${row.id}. Then connect your tool to localhost:1337.`;
      return;
    }
    const form = document.createElement("form");
    form.method = "POST";
    form.target = "_blank";
    form.action = grant.gateway + "/_locked/open";
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = "ticket";
    input.value = grant.ticket;
    form.append(input);
    document.body.append(form);
    form.submit();
    form.remove();
  }
  async function refresh() {
    if (!panel.isConnected) return;
    const info = await fetch(root + `/api/v1/challenges/${id}`)
      .then((r) => r.json())
      .then((r) => r.data);
    const capabilities = info.locked || {};
    const status = document.getElementById("locked-status");
    if (!info.locked) {
      status.textContent = "Admin previews do not issue team resources.";
      return;
    }
    document.getElementById("locked-controls").replaceChildren();
    const messages = [];
    if (capabilities.artifact) {
      const artifact = await api(`/challenges/${id}/artifact`);
      messages.push(`Personalized file: ${artifact.status}`);
      if (artifact.download) {
        const link = document.createElement("a");
        link.className = "btn btn-outline-primary btn-sm";
        link.textContent = "Download your team's file";
        link.href = root + artifact.download;
        document.getElementById("locked-controls").append(link);
      } else if (["not_requested", "failed"].includes(artifact.status)) {
        button("Generate file", () =>
          api(`/challenges/${id}/artifact`, "POST"),
        );
      }
    }
    if (capabilities.instance) {
      const row = await api(`/challenges/${id}/instance`);
      messages.push(
        `Private instance: ${row.status}${row.expires_at ? ` · lease ends ${new Date(row.expires_at).toLocaleTimeString()}` : ""}`,
      );
      if (
        ["not_requested", "stopped", "expired", "failed"].includes(row.status)
      )
        button("Start instance", () =>
          api(`/challenges/${id}/instance`, "POST"),
        );
      if (row.status === "running") {
        button(
          capabilities.protocol === "tcp"
            ? "TCP connection instructions"
            : "Open instance",
          () => open(row),
        );
        button("Extend lease", () =>
          api(`/instances/${row.id}/extend`, "POST"),
        );
        button("Reset instance", () =>
          api(`/instances/${row.id}/reset`, "POST"),
        );
        button("Stop instance", () => api(`/instances/${row.id}/stop`, "POST"));
      }
      if (row.error) messages.push(row.error);
    }
    status.textContent =
      messages.join(" · ") || "Admin previews do not issue team resources.";
    const restriction = await api("/restriction");
    document.getElementById("locked-restriction").textContent =
      restriction.restricted
        ? `Team submissions are paused until ${new Date(restriction.until).toLocaleTimeString()}. Contact an organizer for review.`
        : "";
  }
  refresh().catch((error) => {
    document.getElementById("locked-status").textContent = error.message;
  });
  const timer = setInterval(() => {
    if (!panel.isConnected) {
      clearInterval(timer);
      return;
    }
    if (!busy) refresh().catch(() => {});
  }, 8000);
}
CTFd._internal.challenge.postRender = function () {
  // The current CTFd theme inserts modal HTML asynchronously through Alpine.
  const id = String(CTFd._internal.challenge.data.id);
  const find = () => {
    const panel = document.getElementById("locked-panel");
    return panel?.dataset.challenge === id ? panel : null;
  };
  const panel = find();
  if (panel) {
    lockedMount(panel);
    return;
  }
  const observer = new MutationObserver(() => {
    const inserted = find();
    if (inserted) {
      observer.disconnect();
      lockedMount(inserted);
    }
  });
  observer.observe(document.body, { childList: true, subtree: true });
  setTimeout(() => observer.disconnect(), 5000);
};
