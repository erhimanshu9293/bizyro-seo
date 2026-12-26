import type { NextFunction, Request, Response } from "express";
import jwt from "jsonwebtoken";
import { config } from "../config/index.js";

export interface JwtClaims {
  user_id: number;
  agency_id: number;
  role: string;
  permissions: string[];
  client_id?: number;
}

export interface AuthenticatedRequest extends Request {
  auth?: JwtClaims;
}

const UNTRUSTED_IDENTITY_HEADERS = [
  "x-agency-id",
  "x-user-id",
  "x-user-role",
  "x-permissions",
  "x-client-id",
  "x-internal-api-key",
];

/**
 * Strips any identity or internal headers supplied by external callers so they
 * cannot spoof tenant or user identity.
 */
export function stripUntrustedTenantHeaders(
  req: Request,
  _res: Response,
  next: NextFunction
): void {
  for (const header of UNTRUSTED_IDENTITY_HEADERS) {
    delete req.headers[header];
  }
  next();
}

/**
 * Verifies the Bearer JWT signature and expiry, attaching verified claims to req.auth.
 */
export function requireAuth(
  req: AuthenticatedRequest,
  res: Response,
  next: NextFunction
): void {
  const authHeader = req.header("authorization");
  if (!authHeader || !authHeader.startsWith("Bearer ")) {
    res.status(401).json({ error: "Missing or invalid Authorization header" });
    return;
  }

  const token = authHeader.slice("Bearer ".length).trim();
  if (!token) {
    res.status(401).json({ error: "Missing or invalid Authorization header" });
    return;
  }
  try {
    const decoded = jwt.verify(token, config.jwt.secret, {
      algorithms: [config.jwt.algorithm],
      issuer: config.jwt.issuer,
      audience: config.jwt.audience,
    }) as Partial<JwtClaims>;
    const validUserId =
      typeof decoded.user_id === "number" &&
      Number.isInteger(decoded.user_id) &&
      decoded.user_id > 0;
    const validAgencyId =
      typeof decoded.agency_id === "number" &&
      Number.isInteger(decoded.agency_id) &&
      decoded.agency_id > 0;
    const validRole = typeof decoded.role === "string" && decoded.role.trim().length > 0;
    const validPermissions =
      Array.isArray(decoded.permissions) &&
      decoded.permissions.every((p) => typeof p === "string");
    const validClientId =
      decoded.client_id === undefined ||
      (typeof decoded.client_id === "number" &&
        Number.isInteger(decoded.client_id) &&
        decoded.client_id > 0);
    if (!validUserId || !validAgencyId || !validRole || !validPermissions || !validClientId) {
      res.status(401).json({ error: "Malformed JWT claims" });
      return;
    }
    req.auth = decoded as JwtClaims;
    next();
  } catch {
    res.status(401).json({ error: "Invalid or expired JWT token" });
  }
}

/**
 * Enforces RBAC permission at the Node.js gateway layer.
 */
export function requirePermission(permission: string) {
  return (req: AuthenticatedRequest, res: Response, next: NextFunction): void => {
    const perms = req.auth?.permissions ?? [];
    if (!perms.includes(permission)) {
      res.status(403).json({ error: `Forbidden: missing permission '${permission}'` });
      return;
    }
    next();
  };
}

/**
 * Builds trusted internal headers exclusively from verified JWT claims.
 */
export function buildTrustedUpstreamHeaders(claims: JwtClaims): Record<string, string> {
  const headers: Record<string, string> = {
    "X-Agency-Id": String(claims.agency_id),
    "X-User-Id": String(claims.user_id),
    "X-User-Role": claims.role,
    "X-Permissions": claims.permissions.join(","),
  };
  if (claims.client_id !== undefined) {
    headers["X-Client-Id"] = String(claims.client_id);
  }
  return headers;
}
