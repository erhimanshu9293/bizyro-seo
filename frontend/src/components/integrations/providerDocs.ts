import type { WebsiteConnectorType } from "../control-panel/types";

export interface CredentialField {
  key: string;
  label: string;
  placeholder: string;
  secret?: boolean;
  defaultValue?: string;
  helper?: string;
}

export interface ProviderDoc {
  id: string;
  oauthKey?: string;
  name: string;
  shortLabel: string;
  category:
    | "Google Account & OAuth"
    | "Google Business Profile"
    | "GitHub Connection"
    | "Website Connectors"
    | "Reports (Email & WhatsApp)";
  icon: string;
  description: string;
  scopesOrSetup: string;
  envHint: string;
  envSnippet: string;
  officialUrl: string;
  officialLabel: string;
  directAppHref: string;
  directAppLabel: string;
  directConnectorPreset?: WebsiteConnectorType;
  fields: CredentialField[];
  steps: string[];
  importantNote?: string;
}

export const PROVIDER_DOCS: ProviderDoc[] = [
  {
    id: "google_oauth",
    oauthKey: "gmail",
    name: "Google Account (OAuth 2.0)",
    shortLabel: "Google",
    category: "Google Account & OAuth",
    icon: "google",
    description:
      "Master Google login for Gmail discovery, Search Console, GA4 & Business Profile.",
    scopesOrSetup: "OAuth 2.0 + PKCE + single-use state",
    envHint: "GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, ALLOWED_OAUTH_REDIRECT_URIS",
    envSnippet: [
      "GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com",
      "GOOGLE_CLIENT_SECRET=your-client-secret",
      "ALLOWED_OAUTH_REDIRECT_URIS=http://localhost:4000/api/connections/callback",
    ].join("\n"),
    officialUrl: "https://console.cloud.google.com/apis/credentials",
    officialLabel: "Open Google Cloud Console",
    directAppHref: "https://console.cloud.google.com/apis/credentials",
    directAppLabel: "Open Google Cloud Console",
    fields: [
      { key: "GOOGLE_CLIENT_ID", label: "Google Client ID", placeholder: "123456.apps.googleusercontent.com" },
      { key: "GOOGLE_CLIENT_SECRET", label: "Google Client Secret", placeholder: "GOCSPX-...", secret: true },
      { key: "ALLOWED_OAUTH_REDIRECT_URIS", label: "Redirect URI", placeholder: "http://localhost:4000/api/connections/callback", defaultValue: "http://localhost:4000/api/connections/callback" },
    ],
    steps: [
      "Open Google Cloud Console → select or create your Bizyro AI project.",
      "Go to APIs & Services → OAuth consent screen → configure app name, support email, and add test users.",
      "Go to Credentials → Create Credentials → OAuth client ID (Web application).",
      "Add Authorized redirect URIs: http://localhost:4000/api/connections/callback and http://localhost:4000/api/live/google/callback (plus your production domain later).",
      "Copy Client ID & Client Secret into .env (never commit secrets to Git).",
      "Restart backend gateway & FastAPI, then click Connect Google to authorize.",
    ],
    importantNote:
      "Never paste GOOGLE_CLIENT_SECRET into browser localStorage or chat — store it only in local .env / server secrets.",
  },
  {
    id: "gsc",
    oauthKey: "google_search_console",
    name: "Google Search Console",
    shortLabel: "Search Console",
    category: "Google Account & OAuth",
    icon: "google",
    description:
      "Pull real organic clicks, impressions, queries, CTR & indexing status.",
    scopesOrSetup: "webmasters.readonly",
    envHint: "Uses Google OAuth credentials + client property URL",
    envSnippet: [
      "GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com",
      "GOOGLE_CLIENT_SECRET=your-client-secret",
      "# Enable: Google Search Console API in Google Cloud Console",
    ].join("\n"),
    officialUrl: "https://search.google.com/search-console",
    officialLabel: "Open Search Console",
    directAppHref: "https://search.google.com/search-console",
    directAppLabel: "Open Search Console",
    fields: [
      { key: "GOOGLE_CLIENT_ID", label: "Google Client ID", placeholder: "123456.apps.googleusercontent.com" },
      { key: "GOOGLE_CLIENT_SECRET", label: "Google Client Secret", placeholder: "GOCSPX-...", secret: true },
    ],
    steps: [
      "Open Google Cloud Console → APIs & Services → Library → enable 'Google Search Console API'.",
      "Open Google Search Console and verify your client's website property (Domain or URL prefix).",
      "Ensure the Google account you authorize has at least Restricted / Read access to the client property.",
      "In Bizyro AI backend, connect via /api/google/websites/{website_id}/gsc/sync after OAuth.",
    ],
  },
  {
    id: "ga4",
    oauthKey: "google_analytics_4",
    name: "Google Analytics 4",
    shortLabel: "GA4",
    category: "Google Account & OAuth",
    icon: "ga4",
    description:
      "Track organic traffic, conversions & landing page engagement per client.",
    scopesOrSetup: "analytics.readonly",
    envHint: "Uses Google OAuth credentials + GA4 Property ID",
    envSnippet: [
      "GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com",
      "GOOGLE_CLIENT_SECRET=your-client-secret",
      "# Enable: Google Analytics Data API in Google Cloud Console",
    ].join("\n"),
    officialUrl: "https://analytics.google.com/",
    officialLabel: "Open Google Analytics 4",
    directAppHref: "https://analytics.google.com/",
    directAppLabel: "Open GA4 Admin",
    fields: [
      { key: "GOOGLE_CLIENT_ID", label: "Google Client ID", placeholder: "123456.apps.googleusercontent.com" },
      { key: "GOOGLE_CLIENT_SECRET", label: "Google Client Secret", placeholder: "GOCSPX-...", secret: true },
    ],
    steps: [
      "Enable 'Google Analytics Data API' in Google Cloud Console.",
      "Open Google Analytics 4 → Admin → Property Details → copy the numeric Property ID.",
      "Confirm the authorized Google account has Viewer access on the client's GA4 property.",
      "Sync traffic data via /api/google/websites/{website_id}/ga4/sync.",
    ],
  },
  {
    id: "gbp",
    oauthKey: "google_business_profile",
    name: "Google Business Profile (GMB)",
    shortLabel: "GMB",
    category: "Google Business Profile",
    icon: "gmb",
    description:
      "Manage locations, categories, reviews & run read-only Local SEO audits.",
    scopesOrSetup: "business.manage (Google Business API approval required)",
    envHint: "GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET (API approval required)",
    envSnippet: [
      "GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com",
      "GOOGLE_CLIENT_SECRET=your-client-secret",
      "# Enable: My Business Business Information API & Account Management API",
    ].join("\n"),
    officialUrl: "https://business.google.com/",
    officialLabel: "Open Google Business Profile",
    directAppHref: "/?open=gmb",
    directAppLabel: "Open GMB Connector",
    fields: [
      { key: "GOOGLE_CLIENT_ID", label: "Google Client ID", placeholder: "123456.apps.googleusercontent.com" },
      { key: "GOOGLE_CLIENT_SECRET", label: "Google Client Secret", placeholder: "GOCSPX-...", secret: true },
      { key: "ALLOWED_OAUTH_REDIRECT_URIS", label: "Redirect URI", placeholder: "http://localhost:4000/api/connections/callback", defaultValue: "http://localhost:4000/api/connections/callback" },
    ],
    steps: [
      "Open Google Business Profile Manager and verify you are Owner/Manager of the client's listing.",
      "In Google Cloud Console, enable 'My Business Business Information API' and 'My Business Account Management API'.",
      "Submit Google's Business Profile API access request form (required by Google before live review/location sync works).",
      "Until API approval completes, click 'Open GMB Connector' in Bizyro AI to save the client's share link & run read-only website/NAP checks.",
    ],
    importantNote:
      "Google restricts live Business Profile API calls to approved projects — Bizyro AI keeps review counts & ratings empty ('—') until OAuth succeeds (never fabricated). For local dev sign-in, also add http://localhost:4000/api/live/google/callback as an authorized redirect URI.",
  },
  {
    id: "github",
    oauthKey: "github",
    name: "GitHub Organizations & Repos",
    shortLabel: "GitHub",
    category: "GitHub Connection",
    icon: "github",
    description:
      "Read source code, detect framework, create optimization branches & Pull Requests.",
    scopesOrSetup: "read:user, repo (never writes directly to main without approval)",
    envHint: "GITHUB_CLIENT_ID, GITHUB_CLIENT_SECRET",
    envSnippet: [
      "GITHUB_CLIENT_ID=your-github-oauth-client-id",
      "GITHUB_CLIENT_SECRET=your-github-oauth-client-secret",
      "ALLOWED_OAUTH_REDIRECT_URIS=http://localhost:4000/api/connections/callback",
    ].join("\n"),
    officialUrl: "https://github.com/settings/developers",
    officialLabel: "Open GitHub OAuth Apps",
    directAppHref: "/?open=website&connector=nextjs",
    directAppLabel: "Link Client Repository",
    directConnectorPreset: "nextjs",
    fields: [
      { key: "GITHUB_CLIENT_ID", label: "GitHub Client ID", placeholder: "Ov23li..." },
      { key: "GITHUB_CLIENT_SECRET", label: "GitHub Client Secret", placeholder: "ghs_... or OAuth secret", secret: true },
      { key: "ALLOWED_OAUTH_REDIRECT_URIS", label: "Callback URL", placeholder: "http://localhost:4000/api/connections/callback", defaultValue: "http://localhost:4000/api/connections/callback" },
    ],
    steps: [
      "Open GitHub → Settings → Developer settings → OAuth Apps → New OAuth App.",
      "Set Homepage URL to your Bizyro AI URL and Authorization callback URL to http://localhost:4000/api/connections/callback.",
      "Generate a Client Secret and paste both values into .env.",
      "Map each client repository via Control Panel → Connect Website (Next.js / GitHub Repo).",
      "All AI code optimizations open a separate branch & Pull Request for approval before merge.",
    ],
  },
  {
    id: "wordpress",
    name: "WordPress REST API",
    shortLabel: "WordPress",
    category: "Website Connectors",
    icon: "wordpress",
    description:
      "Connect client WordPress sites using Application Passwords for approved updates.",
    scopesOrSetup: "Encrypted server-side credentials",
    envHint: "Endpoint: https://client.com/wp-json/wp/v2",
    envSnippet: [
      "# Per-client connector (stored encrypted in MySQL integrations table):",
      "WP_SITE_URL=https://clientwebsite.com",
      "WP_REST_ENDPOINT=https://clientwebsite.com/wp-json/wp/v2",
      "WP_APP_USER=seo-editor",
      "WP_APP_PASSWORD=xxxx xxxx xxxx xxxx",
    ].join("\n"),
    officialUrl: "https://developer.wordpress.org/rest-api/using-the-rest-api/authentication/",
    officialLabel: "WordPress Auth Docs",
    directAppHref: "/?open=website&connector=wordpress",
    directAppLabel: "Connect WordPress Site",
    directConnectorPreset: "wordpress",
    fields: [
      { key: "WP_SITE_URL", label: "WordPress Site URL", placeholder: "https://clientwebsite.com" },
      { key: "WP_REST_ENDPOINT", label: "REST API Endpoint", placeholder: "https://clientwebsite.com/wp-json/wp/v2" },
      { key: "WP_APP_USER", label: "WordPress Username", placeholder: "seo-editor" },
      { key: "WP_APP_PASSWORD", label: "Application Password", placeholder: "xxxx xxxx xxxx xxxx", secret: true },
    ],
    steps: [
      "Log in to client's WordPress Admin → Users → Profile.",
      "Scroll to 'Application Passwords', enter name 'Bizyro AI SEO', and click Add New.",
      "Copy the generated 24-character password (shown once).",
      "Verify https://clientwebsite.com/wp-json/wp/v2 is reachable over HTTPS.",
      "Click 'Connect WordPress Site' in Bizyro AI to register the client website & test connectivity.",
    ],
    importantNote:
      "Use a dedicated least-privilege WordPress role (Editor/Author) and never store passwords in browser localStorage.",
  },
  {
    id: "laravel",
    name: "Laravel / PHP Custom API",
    shortLabel: "Laravel",
    category: "Website Connectors",
    icon: "laravel",
    description:
      "Connect custom Laravel/PHP websites via authorized bearer-token REST endpoint.",
    scopesOrSetup: "Read/write endpoints protected by approval gate",
    envHint: "Configure via /api/connectors/{integration_id}/test",
    envSnippet: [
      "# Expected client API endpoints (protected by Sanctum/Bearer token):",
      "GET  https://clientwebsite.com/api/seo/pages",
      "POST https://clientwebsite.com/api/seo/meta-update",
      "Authorization: Bearer <scoped-client-token>",
    ].join("\n"),
    officialUrl: "https://laravel.com/docs/sanctum",
    officialLabel: "Laravel Sanctum Docs",
    directAppHref: "/?open=website&connector=laravel",
    directAppLabel: "Connect Laravel Site",
    directConnectorPreset: "laravel",
    fields: [
      { key: "LARAVEL_API_URL", label: "Laravel SEO API Base URL", placeholder: "https://clientwebsite.com/api/seo" },
      { key: "LARAVEL_BEARER_TOKEN", label: "Scoped Bearer Token", placeholder: "sanctum_token...", secret: true },
    ],
    steps: [
      "Create a scoped Sanctum or API token in the client's Laravel app with SEO metadata read/write permissions only.",
      "Expose read-only audit/pages endpoint and approval-gated update endpoint over HTTPS.",
      "Click 'Connect Laravel Site' in Bizyro AI and enter the site URL + REST endpoint.",
      "When backend runs, test connection via POST /api/connectors/{integration_id}/test.",
    ],
  },
  {
    id: "smtp",
    name: "Email Delivery (SMTP)",
    shortLabel: "Email",
    category: "Reports (Email & WhatsApp)",
    icon: "google",
    description:
      "Automatic 10:00 AM Work Plan & 6:00 PM Owner/Client daily reports via email.",
    scopesOrSetup: "TLS SMTP (Gmail App Password, SES, Resend SMTP, etc.)",
    envHint: "SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM_EMAIL",
    envSnippet: [
      "SMTP_HOST=smtp.gmail.com",
      "SMTP_PORT=587",
      "SMTP_USER=reports@bizyrotech.com",
      "SMTP_PASSWORD=your-16-char-app-password",
      "SMTP_FROM_EMAIL=reports@bizyrotech.com",
    ].join("\n"),
    officialUrl: "https://myaccount.google.com/apppasswords",
    officialLabel: "Open Google App Passwords",
    directAppHref: "/?section=reports",
    directAppLabel: "View Daily Report Schedule",
    fields: [
      { key: "SMTP_HOST", label: "SMTP Host", placeholder: "smtp.gmail.com", defaultValue: "smtp.gmail.com" },
      { key: "SMTP_PORT", label: "SMTP Port", placeholder: "587", defaultValue: "587" },
      { key: "SMTP_USER", label: "SMTP Username / Email", placeholder: "reports@bizyrotech.com" },
      { key: "SMTP_PASSWORD", label: "SMTP App Password", placeholder: "16-character app password", secret: true },
      { key: "SMTP_FROM_EMAIL", label: "From Email Address", placeholder: "reports@bizyrotech.com" },
    ],
    steps: [
      "Enable 2-Step Verification on your sending Gmail / Google Workspace account (or use Brevo / Resend / SES SMTP).",
      "Open Google App Passwords → generate a 16-character App Password for 'Bizyro AI'.",
      "Paste SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, and SMTP_FROM_EMAIL into your backend .env.",
      "Restart Celery Worker & Celery Beat — 10:00 AM Morning Plan & 6:00 PM Owner/Client email reports send automatically.",
    ],
  },
  {
    id: "msggo",
    name: "Msggo WhatsApp API",
    shortLabel: "Msggo",
    category: "Reports (Email & WhatsApp)",
    icon: "whatsapp",
    description:
      "Optional WhatsApp daily summary delivery for owner & opted-in clients.",
    scopesOrSetup: "HTTPS Bearer token webhook",
    envHint: "MSGGO_API_URL, MSGGO_API_KEY, OWNER_WHATSAPP_TO",
    envSnippet: [
      "MSGGO_API_URL=https://api.msggo.example/v1/messages",
      "MSGGO_API_KEY=your-msggo-bearer-key",
      "OWNER_WHATSAPP_TO=+9198XXXXXXXX",
    ].join("\n"),
    officialUrl: "https://bizyrotech.com/",
    officialLabel: "Open Bizyro Portal",
    directAppHref: "/?section=reports",
    directAppLabel: "View Report Delivery",
    fields: [
      { key: "MSGGO_API_URL", label: "Msggo API URL", placeholder: "https://api.msggo.example/v1/messages" },
      { key: "MSGGO_API_KEY", label: "Msggo Bearer API Key", placeholder: "msggo_live_...", secret: true },
      { key: "OWNER_WHATSAPP_TO", label: "Owner WhatsApp Number", placeholder: "+9198XXXXXXXX" },
    ],
    steps: [
      "Get your Msggo WhatsApp API endpoint URL and Bearer API key from your Msggo account.",
      "Add MSGGO_API_URL, MSGGO_API_KEY, and OWNER_WHATSAPP_TO (with country code, e.g. +91...) in backend .env.",
      "Restart Celery Worker — when 10:00 AM and 6:00 PM reports run, Bizyro AI sends WhatsApp summaries and logs delivery status in MySQL.",
    ],
    importantNote:
      "If MSGGO_* env vars are blank, Bizyro AI safely marks WhatsApp as 'skipped_unconfigured' without failing email delivery.",
  },
];
