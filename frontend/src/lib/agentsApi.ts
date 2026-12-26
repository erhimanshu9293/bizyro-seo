const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:4000/api";

export interface AgentTaskItem {
  id: number;
  agent_name: string;
  task_type: string;
  status: string;
  depends_on: string[];
  result: Record<string, unknown> | null;
  error_message: string | null;
}

export interface AgentRunDetails {
  workflow_run_id: number;
  website_id: number;
  run_date: string;
  status: string;
  tasks: AgentTaskItem[];
  logs?: Array<{ id: number; stage: string; level: string; message: string; created_at: string }>;
}

async function agentsFetch<T>(path: string, token: string, init?: RequestInit): Promise<T> {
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

export const agentsApi = {
  runOrchestration: (websiteId: number, token: string) =>
    agentsFetch<AgentRunDetails>(`/agents/websites/${websiteId}/run`, token, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  getRunDetails: (websiteId: number, runId: number, token: string) =>
    agentsFetch<AgentRunDetails>(`/agents/websites/${websiteId}/runs/${runId}`, token),
  streamRunEvents: async (
    websiteId: number,
    runId: number,
    token: string,
    onEvent: (eventLine: string) => void
  ): Promise<void> => {
    const res = await fetch(`${API_BASE}/agents/websites/${websiteId}/runs/${runId}/events`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      throw new Error(`SSE error ${res.status}`);
    }
    const text = await res.text();
    for (const block of text.split("\n\n")) {
      const dataLine = block.split("\n").find((l) => l.startsWith("data: "));
      if (dataLine) {
        onEvent(dataLine.slice(6));
      }
    }
  },
};
