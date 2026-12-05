const endpoint = "/api/v1/kn1ghts/bootstrap";

export class BootstrapError extends Error {
  constructor(status) {
    super("Agency bootstrap is unavailable");
    this.status = status;
  }
}

export function bootstrapData(payload) {
  if (payload?.success !== true || !payload.data) throw new BootstrapError();
  const { event, viewer } = payload.data;
  if (event == null) return { event: null };
  if (
    !Number.isFinite(Date.parse(event.start_at)) ||
    !Number.isFinite(Date.parse(event.server_now)) ||
    (event.end_at != null && !Number.isFinite(Date.parse(event.end_at))) ||
    !["upcoming", "open", "ended"].includes(event.state)
  ) {
    throw new BootstrapError();
  }
  return {
    event: {
      name: event.name,
      start_at: event.start_at,
      end_at: event.end_at,
      server_now: event.server_now,
      state: event.state,
      close_status: event.close_status,
    },
    viewer:
      viewer?.authenticated === true
        ? {
            authenticated: true,
            mode: viewer.mode,
            intro_state: viewer.intro_state,
            ...(Number.isInteger(viewer.checkpoint) && {
              checkpoint: viewer.checkpoint,
            }),
            rules_required: viewer.rules_required,
            team_present: viewer.team_present,
          }
        : undefined,
  };
}

export const realAdapter = {
  async bootstrap({ signal, urlRoot = "" } = {}) {
    const response = await fetch(urlRoot + endpoint, {
      credentials: "same-origin",
      cache: "no-store",
      redirect: "error",
      headers: { Accept: "application/json" },
      signal,
    });
    if (!response.ok) throw new BootstrapError(response.status);
    return bootstrapData(await response.json());
  },
};
