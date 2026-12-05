export async function lockedRequest(
  path,
  { nonce, body, method = body ? "POST" : "GET" } = {},
) {
  const response = await fetch("/api/v1/locked/" + path, {
    method,
    credentials: "same-origin",
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(8000),
    headers: {
      Accept: "application/json",
      ...(body && { "Content-Type": "application/json", "CSRF-Token": nonce }),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const payload = await response.json().catch(() => null);
  if (
    !response.ok ||
    payload?.success !== true ||
    !Object.hasOwn(payload, "data")
  ) {
    throw Object.assign(new Error("Locked request failed"), {
      status: response.status,
      detail:
        typeof payload?.error === "string"
          ? payload.error
          : payload?.error?.message,
    });
  }
  return payload.data;
}
