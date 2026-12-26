const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:4000/api";

async function apiFetch<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    throw new Error(`API error ${res.status}: ${await res.text()}`);
  }
  return (await res.json()) as T;
}

export const integrationsApi = {
  listOrgs: (clientId: number, token: string) =>
    apiFetch<Array<{ id: number; login: string }>>(`/github/orgs?client_id=${clientId}`, token),
  listRepos: (clientId: number, org: string, token: string) =>
    apiFetch<Array<{ id: number; full_name: string; default_branch: string }>>(
      `/github/repos?client_id=${clientId}&org=${encodeURIComponent(org)}`,
      token
    ),
  getTechReport: (repoId: number, token: string) =>
    apiFetch<Record<string, unknown>>(`/github/repositories/${repoId}/technology-report`, token),
  analyzeRepo: (repoId: number, token: string) =>
    apiFetch<Record<string, unknown>>(`/github/repositories/${repoId}/analyze`, token, { method: "POST" }),
  runCrawlAudit: (websiteId: number, token: string) =>
    apiFetch<Record<string, unknown>>(`/audits/websites/${websiteId}/run`, token, { method: "POST", body: JSON.stringify({}) }),
  testConnector: (integrationId: number, token: string) =>
    apiFetch<Record<string, unknown>>(`/connectors/${integrationId}/test`, token, { method: "POST" }),
  listConnections: (clientId: number, token: string) =>
    apiFetch<Array<Record<string, unknown>>>(`/connections?client_id=${clientId}`, token),
};
