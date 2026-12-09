import { Redis } from "@upstash/redis";

// This module belongs to the server-side gateway, never the Vite bundle.
export const redis =
  process.env.UPSTASH_REDIS_REST_URL && process.env.UPSTASH_REDIS_REST_TOKEN
    ? Redis.fromEnv()
    : undefined;
