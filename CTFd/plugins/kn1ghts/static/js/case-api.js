export async function caseRequest(
  path,
  { signal, body, nonce, method = body ? "POST" : "GET", urlRoot = "" } = {},
) {
  const response = await fetch(urlRoot + "/api/v1/kn1ghts/" + path, {
    method,
    body: body ? JSON.stringify(body) : undefined,
    headers: {
      Accept: "application/json",
      ...(body && { "Content-Type": "application/json", "CSRF-Token": nonce }),
    },
    credentials: "same-origin",
    cache: "no-store",
    redirect: "error",
    signal: signal
      ? AbortSignal.any([signal, AbortSignal.timeout(8000)])
      : AbortSignal.timeout(8000),
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok || payload?.success !== true || !payload.data) {
    throw Object.assign(new Error("Agency request failed"), {
      status: response.status,
      code: payload?.error?.code,
      detail: payload?.error?.message,
      details: payload?.error?.details,
      outcome: payload?.data?.status,
      until: payload?.data?.until,
      retryAfter: response.headers.get("Retry-After"),
    });
  }
  return payload.data;
}
