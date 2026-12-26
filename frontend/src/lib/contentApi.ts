const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:4000/api";

async function contentFetch<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    throw new Error(`API error ${res.status}: ${await res.text()}`);
  }
  return (await res.json()) as T;
}

export interface ContentOpportunity {
  topic: string;
  intent: string;
  content_type: string;
  target_keywords: string[];
  priority: string;
}

export interface ContentBrief {
  topic: string;
  content_type: string;
  intent: string;
  primary_keyword: string;
  recommended_title: string;
  recommended_h1: string;
  outline: string[];
  aeo_faqs: Array<{ question: string; answer_guideline: string }>;
  internal_link_recommendations: Array<{ anchor: string; url: string }>;
}

export const contentApi = {
  getOpportunities: (websiteId: number, token: string) =>
    contentFetch<{ website_id: number; opportunities: ContentOpportunity[] }>(
      `/content/websites/${websiteId}/opportunities`,
      token
    ),
  createCalendar: (websiteId: number, token: string) =>
    contentFetch<{ website_id: number; calendar: Array<Record<string, unknown>> }>(
      `/content/websites/${websiteId}/calendar`,
      token,
      { method: "POST", body: JSON.stringify({}) }
    ),
  createBrief: (
    websiteId: number,
    token: string,
    payload: { topic: string; primary_keyword: string; content_type: string; intent: string }
  ) =>
    contentFetch<ContentBrief>(`/content/websites/${websiteId}/brief`, token, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  createDraft: (websiteId: number, token: string, brief: ContentBrief, targetUrl?: string) =>
    contentFetch<{ content_id: number; title: string; status: string; body: string }>(
      `/content/websites/${websiteId}/draft`,
      token,
      { method: "POST", body: JSON.stringify({ brief, target_url: targetUrl }) }
    ),
  reviewDraft: (contentId: number, token: string) =>
    contentFetch<{
      content_id: number;
      status: string;
      quality_check: { passed: boolean; word_count: number; issues: Array<{ code: string }> };
      internal_link_recommendations: Array<{ anchor: string; url: string }>;
    }>(`/content/${contentId}/review`, token, { method: "POST" }),
  submitApproval: (contentId: number, token: string) =>
    contentFetch<{ content_id: number; content_status: string; approval_id: number; approval_status: string }>(
      `/content/${contentId}/submit-approval`,
      token,
      { method: "POST" }
    ),
};
