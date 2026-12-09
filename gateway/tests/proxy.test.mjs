import assert from "node:assert/strict";
import { once } from "node:events";
import { createServer } from "node:http";
import { test } from "node:test";

import app from "../src/index.mjs";

test("the public gateway forwards sample reads to its runtime binding only", async () => {
  const requests = [];
  const backend = createServer((request, response) => {
    requests.push({ url: request.url, cookie: request.headers.cookie });
    response.writeHead(200, {
      "Content-Type": "application/json",
      "Set-Cookie": "internal=1",
    });
    response.end(JSON.stringify({ path: request.url }));
  });
  backend.listen(0, "127.0.0.1");
  await once(backend, "listening");

  const previousBinding = process.env.MEMORYMESH_BACKEND_URL;
  const call = (path, method = "GET") => app.request(`https://memorymesh.example${path}`, {
    method,
    headers: { Cookie: "browser=1" },
  });

  try {
    delete process.env.MEMORYMESH_BACKEND_URL;
    assert.equal((await call("/api/health")).status, 503);

    process.env.MEMORYMESH_BACKEND_URL = `http://127.0.0.1:${backend.address().port}/internal/`;
    const result = await call("/api/query?q=Python%203.10&as_of=2026-03-15");
    assert.equal(result.status, 200);
    assert.deepEqual(await result.json(), { path: "/internal/query?q=Python%203.10&as_of=2026-03-15" });
    assert.equal(result.headers.get("set-cookie"), null);

    assert.equal((await call("/api/claims/clm_123/history")).status, 200);
    assert.equal((await call("/api/demo/reset", "POST")).status, 405);
    assert.equal((await call("/api/bench/run", "POST")).status, 405);
    assert.equal((await call("/api/stream")).status, 204);
    assert.equal((await call("/api/docs")).status, 404);
    assert.equal((await call("/api//other.example/health")).status, 404);
    assert.deepEqual(requests, [
      { url: "/internal/query?q=Python%203.10&as_of=2026-03-15", cookie: undefined },
      { url: "/internal/claims/clm_123/history", cookie: undefined },
    ]);
  } finally {
    if (previousBinding === undefined) delete process.env.MEMORYMESH_BACKEND_URL;
    else process.env.MEMORYMESH_BACKEND_URL = previousBinding;
    backend.close();
    await once(backend, "close");
  }
});
