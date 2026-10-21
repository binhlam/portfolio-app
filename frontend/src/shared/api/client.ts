export type Project = {
  id: string; title: string; summary: string; year: string; context: string; project_type?: string;
  technologies: string[]; thumbnail: string; contributions: string[];
  sections: { heading: string; paragraphs: string[] }[];
  evidence: { label: string; detail: string }[]; limitations: string[];
  status?: string; archive?: boolean; body_html?: string; display_order?: number; revision?: number;
};
export type Health = {
  status: string; database: string; project_count: number;
  chat: 'configured' | 'missing_api_key'; model: string; mcp_transport: string;
};
export type TraceEvent = { step: string; label: string; elapsed_ms: number; data: Record<string, unknown> };
export type ChatResponse = {
  request_id: string; answer: string; sources: { title: string; url: string }[];
  trace: TraceEvent[]; status: 'answered' | 'unsupported';
};

export class ApiError extends Error {
  constructor(message: string, public code = 'request_failed', public trace: TraceEvent[] = []) {
    super(message);
  }
}

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      headers: { 'Content-Type': 'application/json', ...options?.headers },
      signal: options?.signal ?? AbortSignal.timeout(85000),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error;
    throw new ApiError('The portfolio server could not be reached. Please try again.', 'network_error');
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    throw new ApiError(
      typeof detail?.message === 'string' ? detail.message : 'The request could not be completed. Please try again.',
      detail?.code, Array.isArray(detail?.trace) ? detail.trace : [],
    );
  }
  if (data === null) throw new ApiError('The server returned an unreadable response.');
  return data as T;
}


export async function trackView(path: string) {
  if (/^\/(admin|login)(\/|$)/.test(path) || localStorage.getItem('admin-token')) return;
  try {
    await fetch('/api/analytics/track', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path }),
    });
  } catch (e) {
    // Ignore tracking errors
  }
}

export async function excludeAdminTraffic(): Promise<void> {
  const response = await fetch('/api/admin/visitor-chat/exclude-current-ip', {
    method: 'POST', signal: AbortSignal.timeout(5000),
  });
  if (!response.ok) throw new Error('Could not exclude this admin connection.');
}
