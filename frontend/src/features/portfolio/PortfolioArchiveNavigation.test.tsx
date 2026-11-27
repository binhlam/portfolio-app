import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { MemoryRouter, Link } from 'react-router-dom';
import userEvent from '@testing-library/user-event';
import { Portfolio } from './Portfolio';
import type { Project } from '../../shared/api/client';
vi.mock('../chat/FloatingChat', () => ({ FloatingChat: () => null }));
const post: Project = { id: 'recovery', title: 'Account recovery', summary: 'Reviewed requests',
  context: 'Company', year: '2024', project_type: 'Professional project', technologies: ['Ruby'],
  thumbnail: '', contributions: [], sections: [], evidence: [], limitations: [], status: 'published', archive: false };
afterEach(() => localStorage.removeItem('admin-token'));

describe('Public list after archive changes', () => {
  it('refreshes the existing Home after Archive and Restore in Admin without reloading the app', async () => {
    localStorage.setItem('admin-token', 'test-session');
    let saved = { ...post };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      let data: unknown = {};
      if (url === '/api/projects') data = saved.archive ? [] : [saved];
      if (url.startsWith('/api/projects?')) data = [saved];
      if (url === '/api/projects/recovery' && init?.method === 'PUT') {
        saved = JSON.parse(String(init.body)); data = saved;
      }
      if (url === '/api/analytics/public_stats') data = { total: 0, paths: {} };
      return { ok: true, json: async () => data } as Response;
    });
    vi.stubGlobal('fetch', fetchMock);
    const user = userEvent.setup();
    render(<MemoryRouter initialEntries={['/projects']}><Link to="/admin/projects">Manage posts</Link><Link to="/projects">Public projects</Link><Portfolio /></MemoryRouter>);
    await screen.findByRole('heading', { name: 'Account recovery' });
    await user.click(screen.getByRole('link', { name: 'Manage posts' }));
    await user.click(await screen.findByRole('button', { name: 'Archive', exact: true }));
    await user.click(screen.getByRole('switch',{name:'Show archived projects'}));
    await screen.findByText('Archived');
    await user.click(screen.getByRole('link', { name: 'Public projects', exact: true }));
    await screen.findByText('No case studies found for this category.');
    expect(screen.queryByRole('heading', { name: 'Account recovery' })).not.toBeInTheDocument();
    expect(saved.archive).toBe(true);
    await user.click(screen.getByRole('link', { name: 'Manage posts' }));
    await user.click(await screen.findByRole('switch',{name:'Show archived projects'}));
    await user.click(await screen.findByRole('button', { name: 'Restore', exact: true }));
    await screen.findByText('Active');
    await user.click(screen.getByRole('link', { name: 'Public projects', exact: true }));
    await screen.findByRole('heading', { name: 'Account recovery' });
    expect(saved.archive).toBe(false);
    expect(fetchMock.mock.calls.filter(([url]) => url === '/api/projects').length).toBeGreaterThanOrEqual(3);
    // A separate tab can change the database while Home stays mounted.
    saved = { ...saved, archive: true };
    fireEvent(window, new Event('focus'));
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Account recovery' })).not.toBeInTheDocument());
  }, 15000);
});
