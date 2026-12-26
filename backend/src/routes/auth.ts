import crypto from "node:crypto";
import bcrypt from "bcryptjs";
import { Router, type Request, type Response } from "express";
import jwt from "jsonwebtoken";
import { config } from "../config/index.js";
import {
  buildTrustedUpstreamHeaders,
  requireAuth,
  requirePermission,
  type AuthenticatedRequest,
  type JwtClaims,
} from "../middleware/auth.js";
import { createRateLimiter } from "../middleware/rateLimit.js";
import { LoggingEmailSender, type EmailSender } from "../services/mailer.js";
import type { SeoEngineClient } from "../services/seoEngineClient.js";

function hashToken(token: string): string {
  return crypto.createHash("sha256").update(token).digest("hex");
}

function signAccessToken(claims: JwtClaims): string {
  return jwt.sign(claims, config.jwt.secret, {
    algorithm: config.jwt.algorithm,
    issuer: config.jwt.issuer,
    audience: config.jwt.audience,
    expiresIn: config.jwt.accessExpiresIn as jwt.SignOptions["expiresIn"],
  });
}

export interface AuthRateLimits {
  registerMax?: number;
  loginMax?: number;
  refreshMax?: number;
  resetMax?: number;
  windowMs?: number;
}

export function createAuthRouter(
  seoEngineClient: SeoEngineClient,
  emailSender: EmailSender = new LoggingEmailSender(),
  rateLimits: AuthRateLimits = {}
): Router {
  const router = Router();
  const windowMs = rateLimits.windowMs ?? 15 * 60 * 1000;

  const registerLimiter = createRateLimiter({
    keyPrefix: "auth-register",
    windowMs,
    maxRequests: rateLimits.registerMax ?? 10,
  });
  const loginLimiter = createRateLimiter({
    keyPrefix: "auth-login",
    windowMs,
    maxRequests: rateLimits.loginMax ?? 10,
  });
  const refreshLimiter = createRateLimiter({
    keyPrefix: "auth-refresh",
    windowMs,
    maxRequests: rateLimits.refreshMax ?? 30,
  });
  const resetLimiter = createRateLimiter({
    keyPrefix: "auth-reset",
    windowMs,
    maxRequests: rateLimits.resetMax ?? 5,
  });

  router.post("/register", registerLimiter, async (req: Request, res: Response) => {
    try {
      const { agency_name, email, full_name, password, role } = req.body ?? {};
      if (!agency_name || !email || !full_name || typeof password !== "string" || !password) {
        res.status(400).json({ error: "Missing required registration fields" });
        return;
      }

      const password_hash = await bcrypt.hash(String(password), 12);
      const result = await seoEngineClient.forwardTenantRequest({
        method: "POST",
        path: "/api/v1/internal/auth/register",
        body: {
          agency_name,
          email,
          full_name,
          password_hash,
          role: role ?? "agency_owner",
        },
        headers: {},
      });

      res.status(result.status).json(result.data);
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      res.status(502).json({ error: "Registration failed", message });
    }
  });

  router.post("/login", loginLimiter, async (req: Request, res: Response) => {
    try {
      const { email, password } = req.body ?? {};
      if (!email || !password) {
        res.status(400).json({ error: "Email and password are required" });
        return;
      }

      const userRes = await seoEngineClient.forwardTenantRequest({
        method: "GET",
        path: `/api/v1/internal/auth/user-by-email?email=${encodeURIComponent(String(email))}`,
        headers: {},
      });

      if (userRes.status !== 200) {
        res.status(401).json({ error: "Invalid credentials" });
        return;
      }

      const user = userRes.data as {
        user_id: number;
        agency_id: number;
        email: string;
        password_hash: string;
        role: string;
        permissions: string[];
      };

      const valid = await bcrypt.compare(String(password), user.password_hash);
      if (!valid) {
        res.status(401).json({ error: "Invalid credentials" });
        return;
      }

      const refreshToken = crypto.randomBytes(48).toString("hex");
      const expiresAt = new Date(
        Date.now() + config.jwt.refreshExpiresDays * 24 * 3600 * 1000
      ).toISOString();

      const sessionRes = await seoEngineClient.forwardTenantRequest({
        method: "POST",
        path: "/api/v1/internal/auth/sessions",
        body: {
          user_id: user.user_id,
          agency_id: user.agency_id,
          refresh_token_hash: hashToken(refreshToken),
          expires_at: expiresAt,
        },
        headers: {},
      });
      if (sessionRes.status < 200 || sessionRes.status >= 300) {
        res.status(502).json({ error: "Failed to persist login session" });
        return;
      }

      const accessToken = signAccessToken({
        user_id: user.user_id,
        agency_id: user.agency_id,
        role: user.role,
        permissions: user.permissions,
      });

      res.json({
        access_token: accessToken,
        refresh_token: refreshToken,
        token_type: "Bearer",
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      res.status(502).json({ error: "Login failed", message });
    }
  });

  router.post("/refresh", refreshLimiter, async (req: Request, res: Response) => {
    try {
      const { refresh_token } = req.body ?? {};
      if (!refresh_token) {
        res.status(400).json({ error: "refresh_token is required" });
        return;
      }

      const newRefreshToken = crypto.randomBytes(48).toString("hex");
      const newExpiresAt = new Date(
        Date.now() + config.jwt.refreshExpiresDays * 24 * 3600 * 1000
      ).toISOString();

      const rotateRes = await seoEngineClient.forwardTenantRequest({
        method: "POST",
        path: "/api/v1/internal/auth/sessions/rotate",
        body: {
          old_refresh_token_hash: hashToken(String(refresh_token)),
          new_refresh_token_hash: hashToken(newRefreshToken),
          new_expires_at: newExpiresAt,
        },
        headers: {},
      });

      if (rotateRes.status !== 200) {
        res.status(401).json({ error: "Invalid or revoked refresh token" });
        return;
      }

      const claims = rotateRes.data as JwtClaims;
      const accessToken = signAccessToken(claims);
      res.json({
        access_token: accessToken,
        refresh_token: newRefreshToken,
        token_type: "Bearer",
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      res.status(502).json({ error: "Token refresh failed", message });
    }
  });

  router.post("/logout", async (req: Request, res: Response) => {
    try {
      const { refresh_token } = req.body ?? {};
      if (refresh_token) {
        await seoEngineClient.forwardTenantRequest({
          method: "POST",
          path: "/api/v1/internal/auth/sessions/revoke",
          body: { refresh_token_hash: hashToken(String(refresh_token)) },
          headers: {},
        });
      }
      res.json({ status: "logged_out" });
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      res.status(502).json({ error: "Logout failed", message });
    }
  });

  router.post(
    "/password-reset/request",
    resetLimiter,
    async (req: Request, res: Response) => {
      try {
        const { email } = req.body ?? {};
        if (!email) {
          res.status(400).json({ error: "email is required" });
          return;
        }

        const rawToken = crypto.randomBytes(32).toString("hex");
        const expiresAt = new Date(Date.now() + 3600 * 1000).toISOString();

        const result = await seoEngineClient.forwardTenantRequest({
          method: "POST",
          path: "/api/v1/internal/auth/password-reset/request",
          body: {
            email,
            token_hash: hashToken(rawToken),
            expires_at: expiresAt,
          },
          headers: {},
        });

        const data = result.data as { user_id?: number };
        if (result.status >= 200 && result.status < 300 && data?.user_id) {
          const resetUrl = `${config.frontendUrl}/reset-password?token=${rawToken}`;
          await emailSender.sendPasswordResetEmail({
            to: String(email),
            resetUrl,
          });
        }

        res.json({ status: "if_account_exists_reset_issued" });
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        res.status(502).json({ error: "Password reset request failed", message });
      }
    }
  );

  router.post(
    "/password-reset/confirm",
    resetLimiter,
    async (req: Request, res: Response) => {
      try {
        const { token, new_password } = req.body ?? {};
        if (!token || !new_password) {
          res.status(400).json({ error: "token and new_password are required" });
          return;
        }

        const new_password_hash = await bcrypt.hash(String(new_password), 12);
        const result = await seoEngineClient.forwardTenantRequest({
          method: "POST",
          path: "/api/v1/internal/auth/password-reset/confirm",
          body: {
            token_hash: hashToken(String(token)),
            new_password_hash,
          },
          headers: {},
        });

        res.status(result.status).json(result.data);
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        res
          .status(502)
          .json({ error: "Password reset confirmation failed", message });
      }
    }
  );

  router.post(
    "/users/:userId/role",
    requireAuth,
    requirePermission("agency:write"),
    async (req: AuthenticatedRequest, res: Response) => {
      try {
        const userId = String(req.params.userId ?? "");
        if (!/^\d+$/.test(userId)) {
          res.status(400).json({ error: "userId must be a positive integer" });
          return;
        }
        const { role } = req.body ?? {};
        if (!role || typeof role !== "string") {
          res.status(400).json({ error: "role is required" });
          return;
        }
        const result = await seoEngineClient.forwardTenantRequest({
          method: "POST",
          path: `/api/v1/internal/auth/users/${userId}/role`,
          body: { role },
          headers: buildTrustedUpstreamHeaders(req.auth!),
        });
        res.status(result.status).json(result.data);
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        res.status(502).json({ error: "Role update failed", message });
      }
    }
  );

  return router;
}
