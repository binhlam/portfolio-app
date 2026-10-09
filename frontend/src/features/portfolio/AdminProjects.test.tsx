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
    const project = { id: 'original', title: 'Original', year: '2024', status: 'published', archive: false,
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

    const btn = screen.getByRole('button', { name: /Create New Post/i });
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
