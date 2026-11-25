import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { it, expect, vi, beforeEach } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AdminProjectEditor } from './AdminProjectEditor';

vi.mock('react-quill-new', () => ({ default: ({ value }: { value: string }) => <div data-testid="quill">{value}</div> }));

const stored = {
  id: 'platform', title: 'Portfolio platform', summary: 'Summary', year: '2026', context: 'Own work',
  project_type: 'Professional project', status: 'published', archive: false, technologies: ['React'],
  thumbnail: '', contributions: [], sections: [], evidence: [], limitations: [], body_html: '<p>Body</p>', revision: 3,
};

beforeEach(() => {
  global.fetch = vi.fn()
    .mockResolvedValueOnce({ ok: true, json: async () => stored })
    .mockImplementation(async (_url: string, init?: RequestInit) => ({ ok: true, json: async () => JSON.parse(String(init?.body)) }));
});

it('offers Personal project and saves it as the project type', async () => {
  const saved = vi.fn();
  render(<MemoryRouter initialEntries={['/admin/projects/platform/edit']}><Routes>
    <Route path="/admin/projects/:id/edit" element={<AdminProjectEditor onProjectSaved={saved} />} />
    <Route path="/projects/:id" element={<p>Saved view</p>} />
  </Routes></MemoryRouter>);
  await screen.findByDisplayValue('Portfolio platform');
  fireEvent.mouseDown(screen.getByRole('combobox', { name: 'Project Type' }));
  expect(screen.queryByText('Open Source contribution')).not.toBeInTheDocument();
  await userEvent.click(await screen.findByTitle('Personal project'));
  await userEvent.click(screen.getByRole('button', { name: 'Save Post' }));
  await waitFor(() => expect(saved).toHaveBeenCalledOnce());
  const [url, init] = (fetch as ReturnType<typeof vi.fn>).mock.calls[1];
  expect(url).toBe('/api/projects/platform');
  expect(JSON.parse(init.body)).toMatchObject({ id: 'platform', project_type: 'Personal project', revision: 3 });
});
