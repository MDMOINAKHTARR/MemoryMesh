import { Hono } from "hono";
import proxy from "../proxy.mjs";

const app = new Hono();
app.all("*", (context) => proxy.fetch(context.req.raw));

export default app;
