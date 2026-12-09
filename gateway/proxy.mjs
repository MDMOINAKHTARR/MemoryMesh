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
const headers = { "Cache-Control": "no-store" };

function error(status, detail, extraHeaders) {
  return Response.json({ detail }, { status, headers: { ...headers, ...extraHeaders } });
}

export default {
  async fetch(request) {
    const publicUrl = new URL(request.url);
    if (!publicUrl.pathname.startsWith("/api/")) return error(404, "Not found");
    if (request.method !== "GET") {
      return error(405, "The hosted sample workspace is read-only.", { Allow: "GET" });
    }

    // Vercel routes into this service without stripping the public prefix.
    const path = publicUrl.pathname.slice("/api".length);
    if (path === "/stream") return new Response(null, { status: 204, headers });
    if (!demoRoutes.has(path) && !claimDetail.test(path)) return error(404, "Not found");

    const binding = process.env.MEMORYMESH_BACKEND_URL;
    if (!binding) return error(503, "The MemoryMesh backend service binding is unavailable.");
    try {
      const target = new URL(binding);
      target.pathname = `${target.pathname.replace(/\/+$/, "")}${path}`;
      target.search = publicUrl.search;

      const response = await fetch(target, {
        headers: { Accept: "application/json" },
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
