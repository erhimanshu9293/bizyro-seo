const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:4000/api";

export interface AeoAnalysisResponse {
  aeo_metric_id: number;
  website_id: number;
  questions: Array<{ question: string; question_type: string; discovery_source: string }>;
  answers: Array<{
    question: string;
    answer: string | null;
    evidence_status: string;
    traceability: { source_url: string; source_title: string; source_excerpt: string } | null;
  }>;
  entity_clarity: {
    brand_name: string;
    entity_clarity_score: number;
    recommendations: string[];
  };
  schema_recommendations: {
    organization_schema: Record<string, unknown>;
    faq_schema: Record<string, unknown> | null;
    disclaimer: string;
  };
  answer_readiness: {
    answer_readiness_score: number;
    score_type: string;
    disclaimer: string;
  };
}

export const aeoApi = {
  analyze: async (websiteId: number, token: string): Promise<AeoAnalysisResponse> => {
    const res = await fetch(`${API_BASE}/aeo/websites/${websiteId}/analyze`, {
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
    return (await res.json()) as AeoAnalysisResponse;
  },
};
