import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { it, expect, vi, beforeEach } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AdminProjectEditor } from './AdminProjectEditor';

// Mimics Quill 2.0.3: after loading a value it fires onChange (source 'api') with getSemanticHTML(),
// which writes spaces as &nbsp; and, without a table module, drops table markup.
vi.mock('react-quill-new', async () => {
  const { useEffect, useRef } = await import('react');
  type Props = { value: string; readOnly?: boolean; onChange?: (html: string, delta: unknown, source: string) => void };
  const semantic = (html: string) => html.replace(/<\/?(table|thead|tbody|tr|td|th)[^>]*>/g, '').replace(/ (?![^<]*>)/g, '&nbsp;');
  return { default: ({ value, readOnly, onChange }: Props) => {
    const loaded = useRef(false);
    useEffect(() => {
      if (value && !loaded.current) { loaded.current = true; onChange?.(semantic(value), {}, 'api'); }
    }, [value, onChange]);
    return <div data-testid="quill" data-readonly={String(!!readOnly)}>
      {value}
      <button type="button" onClick={() => !readOnly && onChange?.(semantic('<p>Edited body with ordinary spaces</p>'), {}, 'user')}>simulate user edit</button>
      <button type="button" onClick={() => onChange?.(semantic('<p>Forced edit</p>'), {}, 'user')}>force user edit</button>
    </div>;
  } };
});

const stored = {
  id: 'platform', title: 'Portfolio platform', summary: 'Summary', year: '2026', context: 'Own work',
  project_type: 'Professional project', status: 'published', archive: false, technologies: ['React'],
  thumbnail: '', contributions: [], sections: [], evidence: [], limitations: [], body_html: '<p>Body</p>', revision: 3,
};

const mockFetch = (project: typeof stored) => {
  global.fetch = vi.fn()
    .mockResolvedValueOnce({ ok: true, json: async () => project })
    .mockImplementation(async (_url: string, init?: RequestInit) => ({ ok: true, json: async () => JSON.parse(String(init?.body)) }));
};

beforeEach(() => mockFetch(stored));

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

const plainBody = '<h2>Design notes</h2><p>Plain text with  double spaces &amp; an <a href="https://example.com/a b">link</a>.</p>';
const tableBody = '<p>Results below.</p><table><thead><tr><th>Metric</th><th>Value</th></tr></thead><tbody><tr><td>p95 latency</td><td>120 ms</td></tr></tbody></table><p>After the table.</p>';

const renderEditor = async (project: typeof stored) => {
  mockFetch(project);
  const saved = vi.fn();
  render(<MemoryRouter initialEntries={[`/admin/projects/${project.id}/edit`]}><Routes>
    <Route path="/admin/projects/:id/edit" element={<AdminProjectEditor onProjectSaved={saved} />} />
    <Route path="/projects/:id" element={<p>Saved view</p>} />
  </Routes></MemoryRouter>);
  await screen.findByDisplayValue(project.title);
  return saved;
};

const savedPayload = async (saved: ReturnType<typeof vi.fn>) => {
  await userEvent.click(screen.getByRole('button', { name: 'Save Post' }));
  await waitFor(() => expect(saved).toHaveBeenCalledOnce());
  const [, init] = (fetch as ReturnType<typeof vi.fn>).mock.calls[1];
  return JSON.parse(init.body);
};

it.each([
  ['without tables', plainBody],
  ['with tables', tableBody],
])('saves an untouched body byte-identical (%s)', async (_label, body) => {
  const saved = await renderEditor({ ...stored, body_html: body });
  const payload = await savedPayload(saved);
  expect(payload.body_html).toBe(body);
});

it('keeps the body byte-identical when only metadata changes', async () => {
  const saved = await renderEditor({ ...stored, body_html: plainBody });
  await userEvent.clear(screen.getByLabelText('Topic / Title'));
  await userEvent.type(screen.getByLabelText('Topic / Title'), 'Renamed platform');
  fireEvent.mouseDown(screen.getByRole('combobox', { name: 'Project Type' }));
  await userEvent.click(await screen.findByTitle('Personal project'));
  const payload = await savedPayload(saved);
  expect(payload).toMatchObject({ title: 'Renamed platform', project_type: 'Personal project' });
  expect(payload.body_html).toBe(plainBody);
});

it('saves a real body edit with ordinary spaces instead of &nbsp;', async () => {
  const saved = await renderEditor({ ...stored, body_html: plainBody });
  await userEvent.click(screen.getByRole('button', { name: 'simulate user edit' }));
  const payload = await savedPayload(saved);
  expect(payload.body_html).toBe('<p>Edited body with ordinary spaces</p>');
  expect(payload.body_html).not.toContain('&nbsp;');
});

it('locks the body of a post with tables so saving cannot damage it', async () => {
  const saved = await renderEditor({ ...stored, body_html: tableBody });
  expect(screen.getByText('Body editing is disabled for this post')).toBeInTheDocument();
  expect(screen.getByTestId('quill')).toHaveAttribute('data-readonly', 'true');
  await userEvent.click(screen.getByRole('button', { name: 'force user edit' }));
  const payload = await savedPayload(saved);
  expect(payload.body_html).toBe(tableBody);
});
