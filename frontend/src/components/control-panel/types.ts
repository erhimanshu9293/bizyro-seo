export type WebsiteConnectorType =
  | "wordpress"
  | "laravel"
  | "nextjs"
  | "react"
  | "rest_api"
  | "crawler_only";

export type GmbConnectionStatus = "not_connected" | "share_link_saved" | "oauth_connected";

export interface ManagedWebsite {
  id: string;
  domain: string;
  url: string;
  connectorType: WebsiteConnectorType;
  endpointOrRepo?: string;
  status: "connected" | "pending_oauth" | "crawler_only";
  lastAuditAt?: string;
  seoScore: number | null; // null until a real audit runs — never fabricate scores
}

export interface ManagedGmbProfile {
  businessName: string;
  location: string;
  shareLink: string;
  category?: string;
  locationsCount: number;
  status: GmbConnectionStatus;
  lastCheckedAt?: string;
}

export interface ManagedClient {
  id: string;
  name: string;
  industry: string;
  location: string;
  email: string;
  whatsapp?: string;
  avatarColor: string;
  status: "active" | "paused";
  websites: ManagedWebsite[];
  gmb: ManagedGmbProfile | null;
  integrations: string[]; // e.g. ["google", "ga4", "gsc", "wordpress", "github"]
  createdAt: string;
}

export interface ActivityEntry {
  id: string;
  kind: "audit" | "website" | "gmb" | "client" | "workflow";
  title: string;
  subtitle: string;
  timestamp: string;
}

export const CONNECTOR_LABELS: Record<WebsiteConnectorType, string> = {
  wordpress: "WordPress REST API",
  laravel: "Laravel / PHP Custom API",
  nextjs: "Next.js / GitHub Repo",
  react: "React / Generic REST API",
  rest_api: "Authorized REST API",
  crawler_only: "Read-Only Crawler",
};

export const AVATAR_PALETTE = [
  "#3b2a8c",
  "#dc2626",
  "#0891b2",
  "#d97706",
  "#7c3aed",
  "#059669",
  "#2563eb",
  "#9f1239",
];

// Only the real pilot client explicitly supplied by the user — zero fabricated metrics.
export const INITIAL_CLIENTS: ManagedClient[] = [
  {
    id: "client-bizyro-pilot",
    name: "Bizyro Technologies Pvt. Ltd.",
    industry: "IT Services",
    location: "Hisar, Haryana",
    email: "",
    whatsapp: "",
    avatarColor: "#2e1f7a",
    status: "active",
    websites: [
      {
        id: "web-bizyro-1",
        domain: "bizyrotech.com",
        url: "https://bizyrotech.com/",
        connectorType: "crawler_only",
        status: "crawler_only",
        seoScore: null,
      },
    ],
    gmb: {
      businessName: "Bizyro Technologies Pvt. Ltd.",
      location: "Hisar, Haryana",
      shareLink: "https://share.google/LKcOtsfzp6V049lMs",
      category: "IT Services & Software Company",
      locationsCount: 1,
      status: "share_link_saved",
    },
    integrations: ["google"],
    createdAt: new Date().toISOString(),
  },
];

export const INITIAL_ACTIVITIES: ActivityEntry[] = [
  {
    id: "act-init-gmb",
    kind: "gmb",
    title: "GBP share link saved (OAuth pending)",
    subtitle: "Bizyro Technologies Pvt. Ltd.",
    timestamp: "Pilot setup",
  },
  {
    id: "act-init-web",
    kind: "website",
    title: "Pilot website registered",
    subtitle: "bizyrotech.com · Read-only",
    timestamp: "Pilot setup",
  },
  {
    id: "act-init-sched",
    kind: "workflow",
    title: "Daily autonomous loop configured",
    subtitle: "Celery Beat · 10:00 AM IST",
    timestamp: "Asia/Kolkata",
  },
];

export function extractDomain(rawUrl: string): string {
  const cleaned = rawUrl.trim();
  try {
    const u = new URL(cleaned.startsWith("http") ? cleaned : `https://${cleaned}`);
    return u.hostname.replace(/^www\./, "");
  } catch {
    return cleaned.replace(/^https?:\/\//, "").replace(/^www\./, "").split("/")[0] || cleaned;
  }
}

export function normalizeUrl(rawUrl: string): string {
  const cleaned = rawUrl.trim();
  if (!cleaned) return "";
  return cleaned.startsWith("http://") || cleaned.startsWith("https://")
    ? cleaned
    : `https://${cleaned}`;
}

export function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "C";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[1][0]).toUpperCase();
}
