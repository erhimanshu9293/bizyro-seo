import dotenv from "dotenv";

dotenv.config({ path: "../.env" });
dotenv.config();

export const config = {
  port: Number(process.env.BACKEND_PORT ?? 4000),
  nodeEnv: process.env.APP_ENV ?? process.env.NODE_ENV ?? "development",
  frontendUrl: (process.env.FRONTEND_URL ?? "http://localhost:3000").replace(/\/+$/, ""),
  jwt: {
    secret: process.env.JWT_SECRET ?? "change-me-in-production-min-32-chars",
    accessExpiresIn: process.env.JWT_ACCESS_EXPIRES_IN ?? "15m",
    refreshExpiresDays: Number(process.env.JWT_REFRESH_EXPIRES_DAYS ?? 30),
    issuer: process.env.JWT_ISSUER ?? "bizyro-seo-auth",
    audience: process.env.JWT_AUDIENCE ?? "bizyro-seo-api",
    algorithm: "HS256" as const,
  },
  seoEngine: {
    baseUrl: process.env.SEO_ENGINE_BASE_URL ?? "http://127.0.0.1:8000",
    apiKey: process.env.SEO_ENGINE_API_KEY ?? "change-me-internal-api-key",
    timeoutMs: Number(process.env.SEO_ENGINE_TIMEOUT_MS ?? 30_000),
  },
};
