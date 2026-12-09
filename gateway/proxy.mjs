const demoRoutes = new Set([
  "/health",
  "/meta",
  "/graph",
  "/claims",
  "/claims/history",
  "/decisions",
  "/sources",
  "/review",
  "/memory/search",
  "/query",
  "/demo/events",
  "/bench/results",
  "/bench/status",
]);
const claimDetail = /^\/claims\/[a-zA-Z0-9_-]+\/(?:history|confidence-curve)$/;
const sandboxWrites = new Set(["/ingest", "/demo/reset", "/demo/seed"]);
const sandboxId = /^[0-9a-f]{64}$/;
const headers = { "Cache-Control": "no-store" };

function error(status, detail, extraHeaders) {
  return Response.json({ detail }, { status, headers: { ...headers, ...extraHeaders } });
}

export default {
  async fetch(request) {
    const publicUrl = new URL(request.url);
    if (!publicUrl.pathname.startsWith("/api/")) return error(404, "Not found");
    // Vercel routes into this service without stripping the public prefix.
    const path = publicUrl.pathname.slice("/api".length);
    const writeRoute = sandboxWrites.has(path);
    const method = writeRoute ? "POST" : "GET";
    if (request.method !== method) return error(405, "Method not allowed.", { Allow: method });
    if (path === "/stream") return new Response(null, { status: 204, headers });
    if (!writeRoute && !demoRoutes.has(path) && !claimDetail.test(path)) return error(404, "Not found");

    const session = request.headers.get("x-memorymesh-sandbox") ?? "";
    const hasSession = sandboxId.test(session);
    if (writeRoute && !hasSession) return error(400, "A browser sandbox is required.");
    const upstreamHeaders = { Accept: "application/json" };
    if (hasSession) upstreamHeaders["X-MemoryMesh-Sandbox"] = session;

    const binding = process.env.MEMORYMESH_BACKEND_URL;
    if (!binding) return error(503, "The MemoryMesh backend service binding is unavailable.");
    try {
      const target = new URL(binding);
      target.pathname = `${target.pathname.replace(/\/+$/, "")}${path}`;
      target.search = publicUrl.search;

      let body;
      if (path === "/ingest") {
        body = await request.arrayBuffer();
        if (body.byteLength > 16 * 1024) return error(413, "Claim payload is too large.");
        upstreamHeaders["Content-Type"] = "application/json";
      }
      const response = await fetch(target, {
        method,
        body,
        headers: upstreamHeaders,
        redirect: "manual",
        signal: AbortSignal.timeout(50_000),
      });
      if (response.status >= 300 && response.status < 400) {
        await response.body?.cancel();
        return error(502, "Unexpected redirect from the MemoryMesh backend.");
      }
      return new Response(response.body, {
        status: response.status,
        headers: { ...headers, "Content-Type": response.headers.get("content-type") || "application/json" },
      });
    } catch (cause) {
      if (cause instanceof Error && cause.name === "TimeoutError") {
        return error(504, "The MemoryMesh backend did not respond in time.");
      }
      return error(502, "The MemoryMesh backend is unreachable.");
    }
  },
};
