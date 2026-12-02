const artifactStates = {
  not_requested: "Evidence is ready to request.",
  queued: "Evidence generation queued…",
  generating: "Preparing your team’s evidence…",
  ready: "Your team’s evidence is ready.",
  failed: "Evidence generation failed. You can request it again.",
  expired: "This evidence is no longer available.",
  revoked: "This evidence is no longer available.",
};
const instanceStates = {
  not_requested: "No private instance is running.",
  queued: "Instance provisioning queued…",
  starting: "Establishing the private instance…",
  running: "Private instance running.",
  stopping: "Stopping the private instance…",
  stopped: "Private instance stopped.",
  expired: "Instance lease expired. Start a fresh instance when ready.",
  failed: "Provisioning failed. You can try again.",
  revoked: "This instance is no longer available.",
};
const denied = (error) => [401, 403, 404, 410].includes(error.status);

function obeyRetryAfter(session, error) {
  const value = error.retryAfter;
  if (!value || ![429, 503].includes(error.status)) return;
  const delay = /^\d+$/.test(value)
    ? Number(value) * 1000
    : Date.parse(value) - Date.now();
  if (Number.isFinite(delay) && delay > 0) {
    session.retryUntil = Math.max(
      session.retryUntil,
      performance.now() + delay,
    );
  }
}

async function lockedRequest(path, session, mutate = false) {
  const response = await fetch(session.urlRoot + "/api/v1/locked/" + path, {
    method: mutate ? "POST" : "GET",
    credentials: "same-origin",
    cache: "no-store",
    redirect: "error",
    headers: {
      Accept: "application/json",
      ...(mutate && {
        "Content-Type": "application/json",
        "CSRF-Token": session.nonce,
      }),
    },
    body: mutate ? "{}" : undefined,
    signal: AbortSignal.any([session.signal, AbortSignal.timeout(8000)]),
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok || payload?.success !== true || !payload.data) {
    throw Object.assign(new Error("Resource request failed"), {
      status: response.status,
      retryAfter: response.headers.get("Retry-After"),
    });
  }
  return { data: payload.data, now: Date.parse(response.headers.get("Date")) };
}

function downloadUrl(raw, urlRoot) {
  if (typeof raw !== "string") return null;
  const path = raw.startsWith("/api/v1/locked/") ? urlRoot + raw : raw;
  const candidate = new URL(path, location.origin);
  return candidate.origin === location.origin &&
    !candidate.username &&
    !candidate.password &&
    candidate.pathname.startsWith(urlRoot + "/api/v1/locked/") &&
    /^\/api\/v1\/locked\/artifacts\/[1-9]\d*\/download$/.test(
      candidate.pathname.slice(urlRoot.length),
    )
    ? candidate.href
    : null;
}

function attachmentName(header) {
  const encoded = /filename\*=UTF-8''([^;]+)/i.exec(header || "")?.[1];
  const plain = /filename="?([^";]+)"?/i.exec(header || "")?.[1];
  let name = plain;
  try {
    if (encoded) name = decodeURIComponent(encoded);
  } catch {
    // Use the ordinary filename if an encoded name is malformed.
  }
  return name?.replace(/[\\/:*?"<>|\x00-\x1f]/g, "_").trim() || "team-evidence";
}

function connectionOrigin(raw) {
  const url = new URL(raw);
  if (
    url.protocol !== "https:" ||
    url.username ||
    url.password ||
    url.pathname !== "/" ||
    url.search ||
    url.hash
  )
    throw new Error("Invalid gateway");
  return url.origin;
}

function sendWebTicket(gateway, ticket) {
  if (typeof ticket !== "string" || !ticket)
    throw new Error("Missing gateway ticket");
  const form = document.createElement("form");
  form.method = "POST";
  form.target = "_blank";
  form.rel = "noopener noreferrer";
  form.action = gateway + "/_locked/open";
  const token = document.createElement("input");
  token.type = "hidden";
  token.name = "ticket";
  token.value = ticket;
  form.append(token);
  document.body.append(form);
  try {
    form.submit();
  } finally {
    token.value = "";
    form.remove();
  }
}

export function mountResources(root) {
  const find = (name) => root.querySelector("[data-locked-" + name + "]");
  const evidence = find("evidence");
  const target = find("target");
  const evidenceStatus = find("evidence-status");
  const targetStatus = find("target-status");
  const request = find("request");
  const download = find("download");
  const start = find("start");
  const stop = find("stop");
  const connect = find("connect");
  const refresh = find("refresh");
  const lease = find("lease");
  const instructions = find("instructions");
  const feedback = find("feedback");
  const login = find("login");
  const controls = [request, download, start, stop, connect, refresh];
  let scope;

  function clearConnection() {
    instructions.replaceChildren();
    instructions.hidden = true;
  }

  function clear() {
    if (scope) {
      scope.controller.abort();
      clearInterval(scope.timer);
    }
    scope = undefined;
    root.hidden = evidence.hidden = target.hidden = true;
    evidenceStatus.textContent =
      targetStatus.textContent =
      feedback.textContent =
        "";
    lease.textContent = "";
    lease.hidden = true;
    login.hidden = true;
    for (const control of controls) control.hidden = true;
    clearConnection();
  }

  function expireClock(session) {
    const current = session.instance;
    if (current?.status !== "running" || !Number.isFinite(current.deadline)) {
      lease.hidden = true;
      lease.textContent = "";
      return true;
    }
    const seconds = Math.max(
      0,
      Math.ceil((current.deadline - performance.now()) / 1000),
    );
    lease.hidden = false;
    lease.textContent = seconds
      ? "Lease remaining: " +
        Math.floor(seconds / 60) +
        "m " +
        (seconds % 60) +
        "s"
      : "Lease time elapsed. Refresh to check instance status.";
    if (!seconds) clearConnection();
    return seconds > 0;
  }

  function render(session) {
    if (scope !== session) return;
    const artifact = session.artifact;
    const instance = session.instance;
    evidenceStatus.textContent =
      artifact?.status === "unconfirmed"
        ? "Evidence status could not be checked."
        : artifactStates[artifact?.status] || "Checking evidence status…";
    targetStatus.textContent =
      instance?.status === "unconfirmed"
        ? "Instance status could not be checked."
        : instanceStates[instance?.status] || "Checking instance status…";
    request.hidden = !["not_requested", "failed"].includes(artifact?.status);
    request.textContent =
      artifact?.status === "failed"
        ? "Retry evidence request"
        : "Request evidence";
    download.hidden = artifact?.status !== "ready" || !artifact.url;
    start.hidden = !["not_requested", "stopped", "expired", "failed"].includes(
      instance?.status,
    );
    start.textContent =
      instance?.status === "failed" ? "Retry instance start" : "Start instance";
    stop.hidden = instance?.status !== "running";
    connect.hidden = instance?.status !== "running" || !expireClock(session);
    connect.textContent =
      session.protocol === "tcp"
        ? "Show TCP instructions"
        : "Connect to web instance";
    refresh.hidden = false;
    for (const control of controls) control.disabled = session.busy;
    root.setAttribute("aria-busy", String(session.busy));
  }

  async function status(session, key) {
    try {
      const { data, now } = await lockedRequest(
        "challenges/" + session.id + "/" + key,
        session,
      );
      if (scope !== session) return;
      if (key === "artifact") {
        if (!Object.hasOwn(artifactStates, data.status))
          throw new Error("Unknown evidence status");
        session.artifact = {
          status: data.status,
          url: downloadUrl(data.download, session.urlRoot),
        };
        if (data.status === "ready" && !session.artifact.url)
          throw new Error("Missing evidence link");
      } else {
        if (!Object.hasOwn(instanceStates, data.status))
          throw new Error("Unknown instance status");
        if (
          data.status === "running" &&
          (!Number.isSafeInteger(data.id) || data.id < 1)
        ) {
          throw new Error("Missing instance identity");
        }
        const expiry = Date.parse(data.expires_at);
        if (
          session.instance?.id !== data.id ||
          session.instance?.generation !== data.generation ||
          data.status !== "running"
        )
          clearConnection();
        if (data.status !== "running") {
          lease.hidden = true;
          lease.textContent = "";
        }
        session.instance = {
          status: data.status,
          id: data.id,
          generation: data.generation,
          deadline: Number.isFinite(expiry)
            ? performance.now() +
              expiry -
              (Number.isFinite(now) ? now : Date.now())
            : null,
        };
      }
    } catch (error) {
      if (scope !== session) return;
      obeyRetryAfter(session, error);
      if (error.status === 401) login.hidden = false;
      session[key] = { status: denied(error) ? "revoked" : "unconfirmed" };
      if (key === "instance") {
        clearConnection();
        lease.hidden = true;
        lease.textContent = "";
      }
      if (!denied(error)) session.readFailed = true;
    }
  }

  async function read(session) {
    session.readFailed = false;
    login.hidden = true;
    await Promise.all(session.kinds.map((kind) => status(session, kind)));
    session.pollFailures = session.readFailed ? session.pollFailures + 1 : 0;
    session.nextPoll =
      performance.now() + Math.min(60000, 8000 * 2 ** session.pollFailures);
    if (scope === session && session.readFailed && !feedback.textContent) {
      feedback.textContent =
        "Some resource statuses could not be checked. Refresh to try again.";
    }
  }

  async function run(
    operation,
    { refreshAfter = true, userAction = true } = {},
  ) {
    const session = scope;
    if (!session || session.busy) return;
    if (performance.now() < session.retryUntil) {
      if (userAction)
        feedback.textContent =
          "Resource service is temporarily busy. Try refreshing shortly.";
      return;
    }
    const focused = userAction ? document.activeElement : null;
    session.busy = true;
    if (userAction) feedback.textContent = "";
    render(session);
    try {
      await operation(session);
    } catch (error) {
      if (scope !== session) return;
      obeyRetryAfter(session, error);
      feedback.textContent = denied(error)
        ? "That resource is no longer available. Checking your current access…"
        : "The request could not be confirmed. Check the current status before trying again.";
      clearConnection();
    } finally {
      if (scope === session && refreshAfter) {
        if (performance.now() >= session.retryUntil) await read(session);
        else {
          for (const kind of session.kinds)
            session[kind] = { status: "unconfirmed" };
          lease.hidden = true;
          lease.textContent = "";
        }
      }
      if (scope === session) {
        session.busy = false;
        render(session);
        if (
          focused &&
          controls.includes(focused) &&
          focused.hidden &&
          [document.body, focused].includes(document.activeElement)
        )
          refresh.focus();
      }
    }
  }

  async function saveEvidence(session) {
    const url = session.artifact?.url;
    if (!url) return;
    const response = await fetch(url, {
      credentials: "same-origin",
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.any([session.signal, AbortSignal.timeout(15000)]),
    });
    if (
      !response.ok ||
      !response.headers.get("Content-Disposition")?.startsWith("attachment")
    ) {
      session.artifact = null;
      throw Object.assign(new Error("Download refused"), {
        status: response.status,
        retryAfter: response.headers.get("Retry-After"),
      });
    }
    const blob = await response.blob();
    if (scope !== session) return;
    const href = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = href;
    link.download = attachmentName(response.headers.get("Content-Disposition"));
    link.click();
    setTimeout(() => URL.revokeObjectURL(href), 1000);
    feedback.textContent = "Evidence download started.";
  }

  async function openConnection(session) {
    const row = session.instance;
    if (row?.status !== "running" || !expireClock(session)) return;
    const { data } = await lockedRequest(
      "instances/" + row.id + "/ticket",
      session,
      true,
    );
    if (scope !== session) return;
    if (
      data.instance_id !== row.id ||
      !["web", "tcp"].includes(data.protocol) ||
      (session.protocol && session.protocol !== data.protocol)
    )
      throw new Error("Unexpected connection");
    const gateway = connectionOrigin(data.gateway);
    clearConnection();
    if (data.protocol === "web") {
      sendWebTicket(gateway, data.ticket);
      feedback.textContent =
        "Connection sent to the private gateway in a new tab.";
    } else {
      const text = document.createElement("p");
      text.textContent = "Run the team tunnel, then connect to 127.0.0.1:1337.";
      const command = document.createElement("code");
      command.textContent =
        "python -m runner.cli --platform " +
        location.origin +
        session.urlRoot +
        " --gateway " +
        gateway +
        " --instance " +
        row.id;
      instructions.append(text, command);
      instructions.hidden = false;
    }
  }

  request.addEventListener(
    "click",
    () =>
      void run((session) =>
        lockedRequest("challenges/" + session.id + "/artifact", session, true),
      ),
  );
  download.addEventListener("click", () => void run(saveEvidence));
  start.addEventListener(
    "click",
    () =>
      void run((session) =>
        lockedRequest("challenges/" + session.id + "/instance", session, true),
      ),
  );
  stop.addEventListener(
    "click",
    () =>
      void run((session) =>
        lockedRequest(
          "instances/" + session.instance.id + "/stop",
          session,
          true,
        ),
      ),
  );
  connect.addEventListener("click", () => void run(openConnection));
  refresh.addEventListener(
    "click",
    () => void run(read, { refreshAfter: false }),
  );

  function show(data, nonce) {
    clear();
    const { artifact, instance, protocol } = data.locked || {};
    const kinds = [
      artifact === true && "artifact",
      instance === true && "instance",
    ].filter(Boolean);
    if (
      !Number.isSafeInteger(data.challenge_id) ||
      data.challenge_id < 1 ||
      !kinds.length
    )
      return;
    const controller = new AbortController();
    const session = {
      id: data.challenge_id,
      kinds,
      protocol,
      nonce,
      urlRoot: root.dataset.urlRoot || "",
      controller,
      signal: controller.signal,
      retryUntil: 0,
      nextPoll: 0,
      pollFailures: 0,
    };
    scope = session;
    root.hidden = false;
    evidence.hidden = !kinds.includes("artifact");
    target.hidden = !kinds.includes("instance");
    render(session);
    void run(read, { refreshAfter: false, userAction: false });
    session.timer = setInterval(() => {
      if (scope !== session) return;
      const live = expireClock(session);
      if (!live) connect.hidden = true;
      if (performance.now() >= Math.max(session.nextPoll, session.retryUntil))
        void run(read, { refreshAfter: false, userAction: false });
    }, 1000);
  }

  clear();
  return { show, clear };
}
