import express, { type Express } from "express";
import { config } from "./config/index.js";
import {
  buildTrustedUpstreamHeaders,
  requireAuth,
  requirePermission,
  stripUntrustedTenantHeaders,
  type AuthenticatedRequest,
} from "./middleware/auth.js";
import { createAuthRouter, type AuthRateLimits } from "./routes/auth.js";
import type { EmailSender } from "./services/mailer.js";
import {
  HttpSeoEngineClient,
  type SeoEngineClient,
  type UpstreamHttpMethod,
} from "./services/seoEngineClient.js";

export const SERVICE_NAME = "bizyro-seo-backend";

export function createGatewayApp(
  seoEngineClient: SeoEngineClient = new HttpSeoEngineClient(),
  options?: { emailSender?: EmailSender; rateLimits?: AuthRateLimits }
): Express {
  const app = express();
  app.use(express.json());

  // Explicit CORS allowlist for local (non-production) & configured frontend origins
  const normalizedFrontendUrl = config.frontendUrl.replace(/\/+$/, "");
  const allowedOrigins = new Set(
    config.nodeEnv === "production"
      ? [normalizedFrontendUrl]
      : ["http://localhost:3000", "http://127.0.0.1:3000", normalizedFrontendUrl]
  );
  app.use((req, res, next) => {
    const origin = req.headers.origin;
    if (origin && allowedOrigins.has(origin)) {
      res.setHeader("Access-Control-Allow-Origin", origin);
      res.setHeader("Vary", "Origin");
      res.setHeader("Access-Control-Allow-Methods", "GET,POST,PATCH,PUT,DELETE,OPTIONS");
      res.setHeader("Access-Control-Allow-Headers", "Content-Type,Authorization");
    }
    if (req.method === "OPTIONS") {
      res.status(204).end();
      return;
    }
    next();
  });

  // Strip any untrusted identity/internal headers from all incoming requests
  app.use(stripUntrustedTenantHeaders);

  app.get("/api/health", async (_req, res) => {
    try {
      const engineHealth = await seoEngineClient.checkHealth();
      res.status(200).json({
        service: SERVICE_NAME,
        status: "healthy",
        scheduler: "celery-beat",
        seoEngine: engineHealth,
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      res.status(503).json({
        service: SERVICE_NAME,
        status: "degraded",
        scheduler: "celery-beat",
        seoEngineError: message,
      });
    }
  });

  app.use(
    "/api/auth",
    createAuthRouter(seoEngineClient, options?.emailSender, options?.rateLimits)
  );

  // Local prototype live telemetry routes (disabled in production — never exposes secrets)
  if (config.nodeEnv !== "production") {
    app.get("/api/live/dashboard", async (_req, res) => {
      try {
        const result = await seoEngineClient.forwardTenantRequest({
          method: "GET",
          path: "/api/v1/automation/live-dashboard",
          headers: { "X-Internal-API-Key": config.seoEngine.apiKey },
        });
        res.status(result.status).json(result.data);
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        res.status(502).json({ error: "Failed to load live dashboard", message });
      }
    });

    app.post("/api/live/run", async (req, res) => {
      try {
        const result = await seoEngineClient.forwardTenantRequest({
          method: "POST",
          path: "/api/v1/automation/live-run",
          body: req.body ?? {},
          headers: { "X-Internal-API-Key": config.seoEngine.apiKey },
        });
        res.status(result.status).json(result.data);
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        res.status(502).json({ error: "Failed to run live workflow", message });
      }
    });

    app.get("/api/live/credentials-status", async (_req, res) => {
      try {
        const result = await seoEngineClient.forwardTenantRequest({
          method: "GET",
          path: "/api/v1/automation/credentials-status",
          headers: { "X-Internal-API-Key": config.seoEngine.apiKey },
        });
        res.status(result.status).json(result.data);
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        res.status(502).json({ error: "Failed to load credentials status", message });
      }
    });

    app.post("/api/live/credentials", async (req, res) => {
      try {
        const result = await seoEngineClient.forwardTenantRequest({
          method: "POST",
          path: "/api/v1/automation/credentials",
          body: req.body ?? {},
          headers: { "X-Internal-API-Key": config.seoEngine.apiKey },
        });
        res.status(result.status).json(result.data);
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        res.status(502).json({ error: "Failed to save credentials", message });
      }
    });

    app.post("/api/live/credentials/test-google", async (_req, res) => {
      try {
        const result = await seoEngineClient.forwardTenantRequest({
          method: "POST",
          path: "/api/v1/automation/credentials/test-google",
          body: {},
          headers: { "X-Internal-API-Key": config.seoEngine.apiKey },
        });
        res.status(result.status).json(result.data);
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        res.status(502).json({ error: "Failed to test Google credentials", message });
      }
    });

    app.get("/api/live/google/status", async (_req, res) => {
      try {
        const result = await seoEngineClient.forwardTenantRequest({
          method: "GET",
          path: "/api/v1/automation/google-oauth/status",
          headers: { "X-Internal-API-Key": config.seoEngine.apiKey },
        });
        res.status(result.status).json(result.data);
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        res.status(502).json({ error: "Failed to check Google OAuth status", message });
      }
    });

    app.get("/api/live/google/start", async (req, res) => {
      try {
        const provider =
          typeof req.query.provider === "string"
            ? req.query.provider
            : "google_business_profile";
        const redirectUri = "http://localhost:4000/api/live/google/callback";
        const result = await seoEngineClient.forwardTenantRequest({
          method: "GET",
          path: `/api/v1/automation/google-oauth/start?provider=${encodeURIComponent(
            provider
          )}&redirect_uri=${encodeURIComponent(redirectUri)}`,
          headers: { "X-Internal-API-Key": config.seoEngine.apiKey },
        });
        res.status(result.status).json(result.data);
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        res.status(502).json({ error: "Failed to start Google OAuth", message });
      }
    });

    app.get("/api/live/google/callback", async (req, res) => {
      const code = typeof req.query.code === "string" ? req.query.code : "";
      const state = typeof req.query.state === "string" ? req.query.state : "";
      if (!code || !state) {
        res.redirect(
          "http://127.0.0.1:3000/?section=gmb&oauth=error&reason=missing_code_or_state"
        );
        return;
      }
      try {
        const result = await seoEngineClient.forwardTenantRequest({
          method: "GET",
          path: `/api/v1/automation/google-oauth/callback?code=${encodeURIComponent(
            code
          )}&state=${encodeURIComponent(state)}`,
          headers: { "X-Internal-API-Key": config.seoEngine.apiKey },
        });
        if (result.status >= 200 && result.status < 300) {
          res.redirect("http://127.0.0.1:3000/?section=gmb&oauth=connected");
        } else {
          res.redirect(
            `http://127.0.0.1:3000/?section=gmb&oauth=error&reason=${encodeURIComponent(
              "token_exchange_failed"
            )}`
          );
        }
      } catch {
        res.redirect(
          "http://127.0.0.1:3000/?section=gmb&oauth=error&reason=gateway_error"
        );
      }
    });
  }

  app.get(
    "/api/scheduler/status",
    requireAuth,
    requirePermission("seo:read"),
    async (req, res) => {
      try {
        const runDate =
          typeof req.query.runDate === "string" ? req.query.runDate : undefined;
        const status = await seoEngineClient.getSchedulerStatus(runDate);
        res.json(status);
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        res.status(502).json({ error: "Failed to fetch scheduler status", message });
      }
    }
  );

  app.get(
    "/api/workflows/logs",
    requireAuth,
    requirePermission("seo:read"),
    async (req, res) => {
      try {
        const runDate =
          typeof req.query.runDate === "string" ? req.query.runDate : undefined;
        const clientId =
          typeof req.query.clientId === "string" ? req.query.clientId : undefined;
        if (clientId !== undefined && !/^\d+$/.test(clientId)) {
          res.status(400).json({ error: "clientId must be a positive integer" });
          return;
        }
        const logs = await seoEngineClient.getWorkflowLogs({ runDate, clientId });
        res.json(logs);
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        res.status(502).json({ error: "Failed to fetch workflow logs", message });
      }
    }
  );

  const ALLOWED_PROXY_METHODS = new Set<UpstreamHttpMethod>([
    "GET",
    "POST",
    "PATCH",
    "PUT",
    "DELETE",
  ]);
  const BLOCKED_UPSTREAM_PREFIXES = ["/api/v1/internal/", "/api/v1/automation/"];

  function hasPathTraversal(rawPath: string): boolean {
    if (rawPath.includes("\\") || rawPath.includes("\0") || /(^|\/)\.\.(\/|$)/.test(rawPath)) {
      return true;
    }
    try {
      const decoded = decodeURIComponent(rawPath);
      if (decoded.includes("\\") || decoded.includes("\0") || /(^|\/)\.\.(\/|$)/.test(decoded)) {
        return true;
      }
    } catch {
      return true;
    }
    return false;
  }

  app.all(
    [
      "/api/agencies",
      "/api/agencies/*",
      "/api/clients",
      "/api/clients/*",
      "/api/connections",
      "/api/connections/*",
      "/api/connectors",
      "/api/connectors/*",
      "/api/github",
      "/api/github/*",
      "/api/audits",
      "/api/audits/*",
      "/api/keywords",
      "/api/keywords/*",
      "/api/content",
      "/api/content/*",
      "/api/aeo",
      "/api/aeo/*",
      "/api/geo",
      "/api/geo/*",
      "/api/agents",
      "/api/agents/*",
      "/api/execution",
      "/api/execution/*",
      "/api/google",
      "/api/google/*",
      "/api/local-seo",
      "/api/local-seo/*",
      "/api/reports",
      "/api/reports/*",
      "/api/discovery",
      "/api/discovery/*",
    ],
    requireAuth,
    async (req: AuthenticatedRequest, res) => {
      if (!ALLOWED_PROXY_METHODS.has(req.method as UpstreamHttpMethod)) {
        res.status(405).json({ error: `Method ${req.method} not allowed` });
        return;
      }

      const qIndex = req.originalUrl.indexOf("?");
      const rawPathOnly = qIndex >= 0 ? req.originalUrl.slice(0, qIndex) : req.originalUrl;
      const queryString = qIndex >= 0 ? req.originalUrl.slice(qIndex) : "";
      if (hasPathTraversal(rawPathOnly) || hasPathTraversal(req.path)) {
        res.status(400).json({ error: "Invalid request path" });
        return;
      }

      const upstreamPathOnly = `/api/v1${req.path.replace(/^\/api/, "")}`;
      if (BLOCKED_UPSTREAM_PREFIXES.some((prefix) => upstreamPathOnly.startsWith(prefix))) {
        res.status(403).json({ error: "Forbidden upstream path" });
        return;
      }

      try {
        const trustedHeaders = buildTrustedUpstreamHeaders(req.auth!);
        const method = req.method as UpstreamHttpMethod;
        const result = await seoEngineClient.forwardTenantRequest({
          method,
          path: `${upstreamPathOnly}${queryString}`,
          body: method === "GET" ? undefined : req.body,
          headers: trustedHeaders,
        });
        if (result.status === 204) {
          res.status(204).end();
          return;
        }
        if (
          result.contentType?.includes("text/event-stream") ||
          (typeof result.data === "string" &&
            result.contentType &&
            !result.contentType.includes("application/json"))
        ) {
          res.setHeader("Content-Type", result.contentType);
          res.status(result.status).send(result.data);
          return;
        }
        res.status(result.status).json(result.data);
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        res.status(502).json({ error: "Upstream SEO Engine error", message });
      }
    }
  );

  return app;
}

if (process.env.NODE_ENV !== "test") {
  const app = createGatewayApp();
  app.listen(config.port, () => {
    console.info(
      `[${SERVICE_NAME}] API Gateway listening on port ${config.port} (JWT + RBAC enabled)`
    );
  });
}
