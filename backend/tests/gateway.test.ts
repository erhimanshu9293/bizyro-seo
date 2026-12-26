import http from "node:http";
import type { AddressInfo } from "node:net";
import bcrypt from "bcryptjs";
import jwt from "jsonwebtoken";
import { describe, expect, it, vi } from "vitest";
import { config } from "../src/config/index.js";
import { createGatewayApp, SERVICE_NAME } from "../src/index.js";
import type { EmailSender } from "../src/services/mailer.js";
import type { SeoEngineClient } from "../src/services/seoEngineClient.js";

describe("Node.js API Gateway (Hardened JWT + Rate Limiting + Reset Mailer)", () => {
  function createMockClient(): SeoEngineClient {
    return {
      checkHealth: vi.fn().mockResolvedValue({ status: "ok" }),
      getSchedulerStatus: vi.fn().mockResolvedValue({
        timezone: "Asia/Kolkata",
        scheduler: "celery-beat",
        workflows: [],
      }),
      getWorkflowLogs: vi.fn().mockResolvedValue({
        runDate: "2026-12-26",
        logs: [],
      }),
      forwardTenantRequest: vi.fn().mockResolvedValue({
        status: 200,
        data: [{ id: 1, name: "Acme" }],
      }),
    };
  }

  it("rejects missing, invalid-signature, wrong-issuer, wrong-audience, and expired JWTs", async () => {
    const app = createGatewayApp(createMockClient());
    const server = app.listen(0);
    const { port } = server.address() as AddressInfo;

    try {
      expect((await fetch(`http://127.0.0.1:${port}/api/clients`)).status).toBe(401);

      const wrongIssuer = jwt.sign(
        { user_id: 1, agency_id: 1, role: "agency_owner", permissions: ["client:read"] },
        config.jwt.secret,
        { algorithm: "HS256", issuer: "evil-issuer", audience: config.jwt.audience }
      );
      expect(
        (
          await fetch(`http://127.0.0.1:${port}/api/clients`, {
            headers: { Authorization: `Bearer ${wrongIssuer}` },
          })
        ).status
      ).toBe(401);

      const wrongAudience = jwt.sign(
        { user_id: 1, agency_id: 1, role: "agency_owner", permissions: ["client:read"] },
        config.jwt.secret,
        { algorithm: "HS256", issuer: config.jwt.issuer, audience: "wrong-aud" }
      );
      expect(
        (
          await fetch(`http://127.0.0.1:${port}/api/clients`, {
            headers: { Authorization: `Bearer ${wrongAudience}` },
          })
        ).status
      ).toBe(401);

      const expired = jwt.sign(
        { user_id: 1, agency_id: 1, role: "agency_owner", permissions: ["client:read"] },
        config.jwt.secret,
        {
          algorithm: "HS256",
          issuer: config.jwt.issuer,
          audience: config.jwt.audience,
          expiresIn: -10,
        }
      );
      expect(
        (
          await fetch(`http://127.0.0.1:${port}/api/clients`, {
            headers: { Authorization: `Bearer ${expired}` },
          })
        ).status
      ).toBe(401);
    } finally {
      await new Promise<void>((resolve) => server.close(() => resolve()));
    }
  });

  it("strips spoofed headers and enforces RBAC", async () => {
    const mockClient = createMockClient();
    const app = createGatewayApp(mockClient);
    const server = app.listen(0);
    const { port } = server.address() as AddressInfo;

    try {
      const validToken = jwt.sign(
        {
          user_id: 42,
          agency_id: 7,
          role: "client_user",
          permissions: ["client:read"],
          client_id: 101,
        },
        config.jwt.secret,
        {
          algorithm: "HS256",
          issuer: config.jwt.issuer,
          audience: config.jwt.audience,
          expiresIn: "15m",
        }
      );

      const res = await fetch(`http://127.0.0.1:${port}/api/clients`, {
        headers: {
          Authorization: `Bearer ${validToken}`,
          "X-Agency-Id": "999",
          "X-User-Role": "super_admin",
          "X-Client-Id": "202",
        },
      });
      expect(res.status).toBe(200);
      expect(mockClient.forwardTenantRequest).toHaveBeenCalledWith(
        expect.objectContaining({
          headers: {
            "X-Agency-Id": "7",
            "X-User-Id": "42",
            "X-User-Role": "client_user",
            "X-Permissions": "client:read",
            "X-Client-Id": "101",
          },
        })
      );

      const forbidden = await fetch(`http://127.0.0.1:${port}/api/scheduler/status`, {
        headers: { Authorization: `Bearer ${validToken}` },
      });
      expect(forbidden.status).toBe(403);

      const healthRes = await fetch(`http://127.0.0.1:${port}/api/health`);
      expect(healthRes.status).toBe(200);
      expect(((await healthRes.json()) as Record<string, unknown>).service).toBe(SERVICE_NAME);
    } finally {
      await new Promise<void>((resolve) => server.close(() => resolve()));
    }
  });

  it("enforces login brute-force rate limiting and dispatches password-reset emails", async () => {
    const hash = await bcrypt.hash("CorrectPass123!", 4);
    const mockClient: SeoEngineClient = {
      ...createMockClient(),
      forwardTenantRequest: vi.fn().mockImplementation(async ({ path }) => {
        if (path.includes("user-by-email")) {
          return {
            status: 200,
            data: {
              user_id: 1,
              agency_id: 1,
              email: "owner@acme.test",
              password_hash: hash,
              role: "agency_owner",
              permissions: ["agency:write"],
            },
          };
        }
        if (path.includes("password-reset/request")) {
          return { status: 200, data: { status: "ok", user_id: 1 } };
        }
        return { status: 200, data: {} };
      }),
    };

    const sentEmails: Array<{ to: string; resetUrl: string }> = [];
    const emailSender: EmailSender = {
      async sendPasswordResetEmail(params) {
        sentEmails.push(params);
      },
    };

    const app = createGatewayApp(mockClient, {
      emailSender,
      rateLimits: { loginMax: 2, resetMax: 2, refreshMax: 2, windowMs: 60_000 },
    });
    const server = app.listen(0);
    const { port } = server.address() as AddressInfo;

    try {
      // 2 failed login attempts allowed, 3rd returns 429
      for (let i = 0; i < 2; i++) {
        const r = await fetch(`http://127.0.0.1:${port}/api/auth/login`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email: "owner@acme.test", password: "wrong" }),
        });
        expect(r.status).toBe(401);
      }
      const blocked = await fetch(`http://127.0.0.1:${port}/api/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: "owner@acme.test", password: "wrong" }),
      });
      expect(blocked.status).toBe(429);

      // Password reset sends email without leaking token in response
      const resetRes = await fetch(`http://127.0.0.1:${port}/api/auth/password-reset/request`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: "owner@acme.test" }),
      });
      expect(resetRes.status).toBe(200);
      const resetBody = await resetRes.text();
      expect(resetBody).not.toContain("token=");
      expect(sentEmails).toHaveLength(1);
      expect(sentEmails[0].to).toBe("owner@acme.test");
      expect(sentEmails[0].resetUrl).toContain("/reset-password?token=");
    } finally {
      await new Promise<void>((resolve) => server.close(() => resolve()));
    }
  });

  it("preserves query strings, omits body on GET, forwards PUT/204, and streams SSE verbatim", async () => {
    const ssePayload = 'event: agent_log\ndata: {"id":1,"stage":"crawl"}\n\n';
    const mockClient: SeoEngineClient = {
      ...createMockClient(),
      forwardTenantRequest: vi.fn().mockImplementation(async ({ path, method }) => {
        if (path.includes("/events")) {
          return {
            status: 200,
            data: ssePayload,
            contentType: "text/event-stream; charset=utf-8",
          };
        }
        if (method === "DELETE") {
          return { status: 204, data: "" };
        }
        return { status: 200, data: { ok: true, path, method } };
      }),
    };
    const app = createGatewayApp(mockClient);
    const server = app.listen(0);
    const { port } = server.address() as AddressInfo;

    const token = jwt.sign(
      { user_id: 1, agency_id: 2, role: "agency_owner", permissions: ["seo:read"] },
      config.jwt.secret,
      {
        algorithm: "HS256",
        issuer: config.jwt.issuer,
        audience: config.jwt.audience,
        expiresIn: "15m",
      }
    );

    try {
      const reposRes = await fetch(
        `http://127.0.0.1:${port}/api/github/repos?client_id=7&org=bizyro`,
        { headers: { Authorization: `Bearer ${token}` } }
      );
      expect(reposRes.status).toBe(200);
      expect(mockClient.forwardTenantRequest).toHaveBeenCalledWith(
        expect.objectContaining({
          method: "GET",
          path: "/api/v1/github/repos?client_id=7&org=bizyro",
          body: undefined,
        })
      );

      const sseRes = await fetch(
        `http://127.0.0.1:${port}/api/agents/websites/1/runs/2/events`,
        { headers: { Authorization: `Bearer ${token}` } }
      );
      expect(sseRes.status).toBe(200);
      expect(sseRes.headers.get("content-type")).toContain("text/event-stream");
      expect(await sseRes.text()).toBe(ssePayload);

      const putRes = await fetch(`http://127.0.0.1:${port}/api/clients/7`, {
        method: "PUT",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ name: "Updated" }),
      });
      expect(putRes.status).toBe(200);
      expect(mockClient.forwardTenantRequest).toHaveBeenCalledWith(
        expect.objectContaining({
          method: "PUT",
          path: "/api/v1/clients/7",
          body: { name: "Updated" },
        })
      );

      const delRes = await fetch(`http://127.0.0.1:${port}/api/clients/7`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });
      expect(delRes.status).toBe(204);
      expect(await delRes.text()).toBe("");
    } finally {
      await new Promise<void>((resolve) => server.close(() => resolve()));
    }
  });

  it("blocks path traversal, rejects malformed JWT claims, and strips X-Internal-API-Key", async () => {
    const mockClient = createMockClient();
    const app = createGatewayApp(mockClient);
    const server = app.listen(0);
    const { port } = server.address() as AddressInfo;

    const validToken = jwt.sign(
      { user_id: 5, agency_id: 9, role: "agency_owner", permissions: ["agency:write"] },
      config.jwt.secret,
      {
        algorithm: "HS256",
        issuer: config.jwt.issuer,
        audience: config.jwt.audience,
        expiresIn: "15m",
      }
    );
    const missingPermsToken = jwt.sign(
      { user_id: 5, agency_id: 9, role: "agency_owner" },
      config.jwt.secret,
      {
        algorithm: "HS256",
        issuer: config.jwt.issuer,
        audience: config.jwt.audience,
        expiresIn: "15m",
      }
    );

    try {
      expect(
        (
          await fetch(`http://127.0.0.1:${port}/api/clients`, {
            headers: { Authorization: `Bearer ${missingPermsToken}` },
          })
        ).status
      ).toBe(401);

      const traversalStatus = await new Promise<number>((resolve, reject) => {
        const req = http.request(
          {
            hostname: "127.0.0.1",
            port,
            path: "/api/clients/%2e%2e/internal/auth/user-by-email?email=a@b.test",
            method: "GET",
            headers: { Authorization: `Bearer ${validToken}` },
          },
          (res) => {
            res.resume();
            res.on("end", () => resolve(res.statusCode ?? 0));
          }
        );
        req.on("error", reject);
        req.end();
      });
      expect(traversalStatus).toBe(400);
      expect(mockClient.forwardTenantRequest).not.toHaveBeenCalled();

      const badUserId = await fetch(
        `http://127.0.0.1:${port}/api/auth/users/abc/role`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${validToken}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ role: "agency_admin" }),
        }
      );
      expect(badUserId.status).toBe(400);

      const spoofRes = await fetch(`http://127.0.0.1:${port}/api/clients`, {
        headers: {
          Authorization: `Bearer ${validToken}`,
          "X-Internal-API-Key": "spoofed-key",
          "X-Permissions": "super:all",
          "X-User-Id": "999",
        },
      });
      expect(spoofRes.status).toBe(200);
      expect(mockClient.forwardTenantRequest).toHaveBeenCalledWith(
        expect.objectContaining({
          headers: {
            "X-Agency-Id": "9",
            "X-User-Id": "5",
            "X-User-Role": "agency_owner",
            "X-Permissions": "agency:write",
          },
        })
      );
    } finally {
      await new Promise<void>((resolve) => server.close(() => resolve()));
    }
  });

  it("disables /api/live/* routes and localhost CORS when nodeEnv is production", async () => {
    const prevEnv = config.nodeEnv;
    const prevFrontend = config.frontendUrl;
    config.nodeEnv = "production";
    config.frontendUrl = "https://app.bizyro.example";

    try {
      const app = createGatewayApp(createMockClient());
      const server = app.listen(0);
      const { port } = server.address() as AddressInfo;
      try {
        for (const [method, path] of [
          ["GET", "/api/live/dashboard"],
          ["POST", "/api/live/run"],
          ["GET", "/api/live/credentials-status"],
          ["POST", "/api/live/credentials"],
          ["POST", "/api/live/credentials/test-google"],
          ["GET", "/api/live/google/status"],
          ["GET", "/api/live/google/start"],
          ["GET", "/api/live/google/callback?code=x&state=y"],
        ] as const) {
          const r = await fetch(`http://127.0.0.1:${port}${path}`, { method });
          expect(r.status).toBe(404);
        }

        const localOrigin = await fetch(`http://127.0.0.1:${port}/api/health`, {
          headers: { Origin: "http://localhost:3000" },
        });
        expect(localOrigin.headers.get("access-control-allow-origin")).toBeNull();

        const prodOrigin = await fetch(`http://127.0.0.1:${port}/api/health`, {
          headers: { Origin: "https://app.bizyro.example" },
        });
        expect(prodOrigin.headers.get("access-control-allow-origin")).toBe(
          "https://app.bizyro.example"
        );
      } finally {
        await new Promise<void>((resolve) => server.close(() => resolve()));
      }
    } finally {
      config.nodeEnv = prevEnv;
      config.frontendUrl = prevFrontend;
    }
  });

  it("rate-limits /api/auth/register and fails login if session persistence fails", async () => {
    const hash = await bcrypt.hash("CorrectPass123!", 4);
    const mockClient: SeoEngineClient = {
      ...createMockClient(),
      forwardTenantRequest: vi.fn().mockImplementation(async ({ path }) => {
        if (path.includes("user-by-email")) {
          return {
            status: 200,
            data: {
              user_id: 1,
              agency_id: 1,
              email: "owner@acme.test",
              password_hash: hash,
              role: "agency_owner",
              permissions: ["agency:write"],
            },
          };
        }
        if (path.includes("/sessions")) {
          return { status: 500, data: { error: "db_error" } };
        }
        return { status: 201, data: { user_id: 2 } };
      }),
    };

    const app = createGatewayApp(mockClient, {
      rateLimits: { registerMax: 1, loginMax: 5, windowMs: 60_000 },
    });
    const server = app.listen(0);
    const { port } = server.address() as AddressInfo;

    try {
      const loginRes = await fetch(`http://127.0.0.1:${port}/api/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: "owner@acme.test", password: "CorrectPass123!" }),
      });
      expect(loginRes.status).toBe(502);

      const firstReg = await fetch(`http://127.0.0.1:${port}/api/auth/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          agency_name: "Acme",
          email: "a@acme.test",
          full_name: "Alice",
          password: "Password123!",
        }),
      });
      expect(firstReg.status).toBe(201);

      const blockedReg = await fetch(`http://127.0.0.1:${port}/api/auth/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          agency_name: "Acme",
          email: "b@acme.test",
          full_name: "Bob",
          password: "Password123!",
        }),
      });
      expect(blockedReg.status).toBe(429);
    } finally {
      await new Promise<void>((resolve) => server.close(() => resolve()));
    }
  });
});
