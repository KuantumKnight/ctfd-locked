export async function caseRequest(path, { signal, body, nonce } = {}) {
  const response = await fetch("/api/v1/kn1ghts/" + path, {
    method: body ? "POST" : "GET",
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
      outcome: payload?.data?.status,
      until: payload?.data?.until,
      retryAfter: response.headers.get("Retry-After"),
    });
  }
  return payload.data;
}
