import { afterEach, describe, expect, it, vi } from 'vitest';
import { request } from './client';

afterEach(() => vi.unstubAllGlobals());

describe('API error handling', () => {
  it('retains structured failure codes and trace events', async () => {
    const trace = [{ step: 'discovery', label: 'Tools found', elapsed_ms: 10, data: {} }];
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: {
      code: 'missing_api_key', message: 'Add a key.', trace,
    } }), { status: 503 })));
    await expect(request('/chat')).rejects.toMatchObject({ message: 'Add a key.', code: 'missing_api_key', trace });
  });

  it('turns unavailable backend errors into a readable message', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    await expect(request('/projects')).rejects.toMatchObject({ code: 'network_error' });
  });
});

