const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:4000/api";

export interface GeoAnalysisResponse {
  website_id: number;
  brand_name: string;
  measurement_date: string;
  crawler_accessibility: {
    crawlers: Record<string, string>;
    disclaimer: string;
  };
  platform_visibility: Array<{
    platform: string;
    observation_status: string;
    visibility_score: number | null;
    citations_count: number | null;
    disclaimer: string;
  }>;
  citation_opportunities: Array<{
    source_url: string;
    platform: string;
    query: string;
    recommended_action: string;
  }>;
}

export const geoApi = {
  analyze: async (websiteId: number, token: string): Promise<GeoAnalysisResponse> => {
    const res = await fetch(`${API_BASE}/geo/websites/${websiteId}/analyze`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({}),
    });
    if (!res.ok) {
      throw new Error(`API error ${res.status}: ${await res.text()}`);
    }
    return (await res.json()) as GeoAnalysisResponse;
  },
};
