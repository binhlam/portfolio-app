import { act, renderHook, waitFor } from '@testing-library/react';
import { beforeEach, afterEach, expect, it, vi } from 'vitest';
import { useLiveProject } from './useLiveProject';
import { request, type Project } from '../../shared/api/client';
vi.mock('../../shared/api/client', () => ({ request: vi.fn() }));
class Events {
 static latest: Events;
 fn: (() => void) | undefined;
 close = vi.fn();
 constructor() { Events.latest = this; }
 addEventListener(_: string, fn: () => void) { this.fn = fn; }
}
beforeEach(() => { vi.stubGlobal('EventSource', Events); vi.mocked(request).mockReset(); });
afterEach(() => { vi.unstubAllGlobals(); });
it('refreshes only article data, announces a change and closes the stream on unmount', async () => {
 const original = { id:'one', title:'Before', revision:1 } as Project;
 vi.mocked(request).mockResolvedValueOnce(original).mockResolvedValueOnce({...original, title:'After',revision:2});
 const {result,unmount}=renderHook(()=>useLiveProject('one',0));
 await waitFor(()=>expect(result.current.project?.title).toBe('Before'));
 await act(async()=>Events.latest.fn?.());
 await waitFor(()=>expect(result.current.project?.title).toBe('After'));
 expect(result.current.updated).toBe(true);
 expect(vi.mocked(request).mock.calls.every(([path])=>path==='/projects/one')).toBe(true);
 unmount();expect(Events.latest.close).toHaveBeenCalledOnce();
});
it('reconnect recheck with unchanged content does not show a false update toast',async()=>{
 vi.mocked(request).mockResolvedValue({id:'one',revision:1} as Project);
 const {result}=renderHook(()=>useLiveProject('one',0));
 await waitFor(()=>expect(result.current.project?.id).toBe('one'));
 await act(async()=>Events.latest.fn?.());
 expect(result.current.updated).toBe(false);
});
