import { render, screen, waitFor } from '@testing-library/react';
import { AdminProjects } from "./AdminProjects";

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { BrowserRouter } from 'react-router-dom';
import userEvent from '@testing-library/user-event';

const { mockNavigate } = vi.hoisted(() => {
  return { mockNavigate: vi.fn() };
});

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual('react-router-dom');
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});
describe('AdminProjects', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    global.fetch = vi.fn();
  });

  const renderComponent = (onProjectSaved = vi.fn()) => {
    return render(
      <BrowserRouter>
        <AdminProjects onProjectSaved={onProjectSaved} />
      </BrowserRouter>
    );
  };

  it('fetches and displays the list of projects', async () => {
    (global.fetch as any).mockResolvedValueOnce({
      ok: true, json: async () => ([
        { id: 'proj-1', title: 'First Project', year: '2023', status: 'PUBLISHED' },
        { id: 'proj-2', title: 'Second Project', year: '2024', status: 'DRAFT' }
      ])
    });

    renderComponent();

    await waitFor(() => {
      expect(screen.getByText('First Project')).toBeInTheDocument();
      expect(screen.getByText('Second Project')).toBeInTheDocument();
    });
  });


  it('archives and restores without changing saved article content', async () => {
    const project = { revision: 1, id: 'original', title: 'Original', year: '2024', status: 'published', archive: false,
      summary: 'Original summary', context: 'Company', project_type: 'Professional project',
      technologies: ['Python'], thumbnail: '', contributions: ['Original contribution'],
      sections: [{ heading: 'Output', paragraphs: ['Original paragraph'] }], evidence: [], limitations: [],
      body_html: '<h2>Output</h2><p>Original paragraph</p>' };
    (global.fetch as any)
      .mockResolvedValueOnce({ ok: true, json: async () => [project] })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ ...project, archive: true }) })
      .mockResolvedValueOnce({ ok: true, json: async () => project });
    const user = userEvent.setup();
    const onProjectSaved = vi.fn();
    renderComponent(onProjectSaved);
    await user.click(await screen.findByRole('button', { name: 'Archive', exact: true }));
    expect(JSON.parse((global.fetch as any).mock.calls[1][1].body)).toEqual({ ...project, archive: true });
    expect(screen.queryByText('Original')).not.toBeInTheDocument();
    await user.click(screen.getByRole('switch',{name:'Show archived projects'}));
    expect(screen.getByText('Archived')).toBeInTheDocument();
    expect(onProjectSaved).toHaveBeenNthCalledWith(1, { ...project, archive: true });
    await user.click(await screen.findByRole('button', { name: 'Restore', exact: true }));
    expect(JSON.parse((global.fetch as any).mock.calls[2][1].body)).toEqual(project);
    await waitFor(() => expect(screen.getByText('Active')).toBeInTheDocument());
    expect(onProjectSaved).toHaveBeenNthCalledWith(2, project);
    expect((global.fetch as any).mock.calls[0][0]).toBe('/api/projects?status=&include_archived=true');
  });

  it('navigates to create new project on button click', async () => {
    (global.fetch as any).mockResolvedValueOnce({ ok: true, json: async () => [] });
    
    const user = userEvent.setup();
    renderComponent();
    
    await waitFor(() => {
      expect(global.fetch).toHaveBeenCalledTimes(1);
    });

    const btn = screen.getByRole('button', { name: /New project/i });
    await user.click(btn);
    
    expect(mockNavigate).toHaveBeenCalledWith('/admin/projects/new');
  });

  it('navigates to project edit on row click', async () => {
    (global.fetch as any).mockResolvedValueOnce({
      ok: true, json: async () => ([
        { id: 'proj-1', title: 'First Project', year: '2023', status: 'PUBLISHED' }
      ])
    });

    const user = userEvent.setup();
    renderComponent();

    await waitFor(() => {
      expect(screen.getByText('First Project')).toBeInTheDocument();
    });

    // In Antd table, the row can be clicked or the title link
    const titleLink = screen.getByText('First Project');
    await user.click(titleLink);

    expect(mockNavigate).toHaveBeenCalledWith('/projects/proj-1');
  });
});


it('publishes and unpublishes the saved draft without changing its article or order', async () => {
  const draft = { id: 'reviewed', title: 'Reviewed article', status: 'draft', revision: 4,
    archive: false, display_order: 7, body_html: '<h2>Source</h2><p>Keep exactly.</p>',
    sections: [{ heading: 'Source', paragraphs: ['Keep exactly.'] }] };
  const published = { ...draft, status: 'published', revision: 5 };
  const unpublished = { ...draft, revision: 6 };
  (global.fetch as any) = vi.fn()
    .mockResolvedValueOnce({ ok: true, json: async () => [draft] })
    .mockResolvedValueOnce({ ok: true, json: async () => published })
    .mockResolvedValueOnce({ ok: true, json: async () => unpublished });
  const onProjectSaved = vi.fn();
  const user = userEvent.setup();
  render(<BrowserRouter><AdminProjects onProjectSaved={onProjectSaved} /></BrowserRouter>);
  await user.click(await screen.findByRole('button', { name: 'Publish', exact: true }));
  expect(JSON.parse((global.fetch as any).mock.calls[1][1].body)).toEqual({ ...draft, status: 'published' });
  await user.click(await screen.findByRole('button', { name: 'Unpublish', exact: true }));
  expect(JSON.parse((global.fetch as any).mock.calls[2][1].body)).toEqual({ ...published, status: 'draft' });
  expect(await screen.findByRole('button', { name: 'Publish', exact: true })).toBeEnabled();
  expect(onProjectSaved).toHaveBeenNthCalledWith(1, published);
  expect(onProjectSaved).toHaveBeenNthCalledWith(2, unpublished);
});

it('keeps a stale draft unpublished when the server rejects publication', async () => {
  (global.fetch as any) = vi.fn()
    .mockResolvedValueOnce({ ok: true, json: async () => [{ id: 'stale', title: 'Stale draft', status: 'draft', revision: 1 }] })
    .mockResolvedValueOnce({ ok: false, status: 409 });
  const onProjectSaved = vi.fn();
  const user = userEvent.setup();
  render(<BrowserRouter><AdminProjects onProjectSaved={onProjectSaved} /></BrowserRouter>);
  await user.click(await screen.findByRole('button', { name: 'Publish', exact: true }));
  expect(await screen.findByText('This project changed. Refresh before publishing or unpublishing.')).toBeInTheDocument();
  expect(screen.getByText('DRAFT')).toBeInTheDocument();
  expect(onProjectSaved).not.toHaveBeenCalled();
});

it('requires restoring an archived draft before publishing', async () => {
  (global.fetch as any) = vi.fn().mockResolvedValueOnce({ ok: true, json: async () => [
    { id: 'archived-draft', title: 'Archived draft', status: 'draft', archive: true }
  ] });
  const user = userEvent.setup();
  render(<BrowserRouter><AdminProjects /></BrowserRouter>);
  await user.click(await screen.findByRole('switch', { name: 'Show archived projects' }));
  expect(await screen.findByRole('button', { name: 'Publish', exact: true })).toBeDisabled();
});
