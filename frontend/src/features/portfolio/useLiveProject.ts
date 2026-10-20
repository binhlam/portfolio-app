import { useEffect, useState } from 'react';
import { request, type Project } from '../../shared/api/client';

/** Refresh the article only. Chat messages and admin proposals are never replayed. */
export function useLiveProject(projectId: string | undefined, attempt: number) {
  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState('');
  const [updated, setUpdated] = useState(false);
  useEffect(() => {
    let stopped = false;
    let busy = false;
    let queued = false;
    let current: Project | null = null;
    let toastTimer: ReturnType<typeof setTimeout> | undefined;
    const controller = new AbortController();
    setProject(null); setError(''); setUpdated(false);
    const reload = async () => {
      if (stopped) return;
      if (busy) { queued = true; return; }
      busy = true;
      try {
        const fresh = await request<Project>(`/projects/${encodeURIComponent(projectId ?? '')}`, { signal: controller.signal });
        if (stopped) return;
        if (current && JSON.stringify(current) !== JSON.stringify(fresh)) {
          setUpdated(true);
          clearTimeout(toastTimer);
          toastTimer = setTimeout(() => setUpdated(false), 4000);
        }
        current = fresh;
        setProject(fresh); setError('');
      } catch (failure) {
        if (!stopped) {
          // A removed/unpublished article must not remain visible as a successful refresh.
          setError(failure instanceof Error ? failure.message : 'Could not refresh this article.');
        }
      } finally {
        busy = false;
        if (queued && !stopped) { queued = false; void reload(); }
      }
    };
    void reload();
    const events = typeof EventSource === 'undefined' ? null : new EventSource('/api/content/events');
    events?.addEventListener('content_updated', reload);
    // EventSource reconnects; server emits a recheck on every new connection.
    return () => {
      stopped = true; controller.abort(); events?.close(); clearTimeout(toastTimer);
    };
  }, [projectId, attempt]);
  return { project, error, updated };
}
