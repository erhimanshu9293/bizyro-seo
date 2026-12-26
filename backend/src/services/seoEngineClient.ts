import axios, { type AxiosInstance } from "axios";
import { config } from "../config/index.js";

export type UpstreamHttpMethod = "GET" | "POST" | "PATCH" | "PUT" | "DELETE";

export interface SeoEngineResponse {
  status: number;
  data: unknown;
  contentType?: string;
}

export interface SeoEngineClient {
  checkHealth(): Promise<{ status: string; [key: string]: unknown }>;
  getSchedulerStatus(runDate?: string): Promise<Record<string, unknown>>;
  getWorkflowLogs(params: {
    runDate?: string;
    clientId?: string;
  }): Promise<Record<string, unknown>>;
  forwardTenantRequest(params: {
    method: UpstreamHttpMethod;
    path: string;
    body?: unknown;
    headers: Record<string, string>;
  }): Promise<SeoEngineResponse>;
}

export class HttpSeoEngineClient implements SeoEngineClient {
  private http: AxiosInstance;

  constructor(baseUrl: string = config.seoEngine.baseUrl) {
    this.http = axios.create({
      baseURL: baseUrl,
      timeout: config.seoEngine.timeoutMs,
      headers: {
        "Content-Type": "application/json",
        "X-Internal-API-Key": config.seoEngine.apiKey,
      },
    });
  }

  async checkHealth(): Promise<{ status: string; [key: string]: unknown }> {
    const response = await this.http.get("/api/v1/health", { timeout: 5_000 });
    return response.data;
  }

  async getSchedulerStatus(runDate?: string): Promise<Record<string, unknown>> {
    const response = await this.http.get("/api/v1/automation/status", {
      params: runDate ? { run_date: runDate } : undefined,
    });
    return response.data;
  }

  async getWorkflowLogs(params: {
    runDate?: string;
    clientId?: string;
  }): Promise<Record<string, unknown>> {
    const response = await this.http.get("/api/v1/automation/logs", {
      params: {
        ...(params.runDate ? { run_date: params.runDate } : {}),
        ...(params.clientId ? { client_id: params.clientId } : {}),
      },
    });
    return response.data;
  }

  async forwardTenantRequest(params: {
    method: UpstreamHttpMethod;
    path: string;
    body?: unknown;
    headers: Record<string, string>;
  }): Promise<SeoEngineResponse> {
    const response = await this.http.request({
      method: params.method,
      url: params.path,
      data: params.method === "GET" ? undefined : params.body,
      headers: params.headers,
      validateStatus: () => true,
    });
    const rawContentType = response.headers?.["content-type"];
    const contentType =
      typeof rawContentType === "string" ? rawContentType : undefined;
    return { status: response.status, data: response.data, contentType };
  }
}
