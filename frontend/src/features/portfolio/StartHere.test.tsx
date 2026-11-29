import { render, screen, within } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { Home } from './Portfolio';
import { START_HERE_PROJECT_IDS, StartHere } from './StartHere';
import type { Project } from '../../shared/api/client';

const project = (id: string, extra: Partial<Project> = {}): Project => ({
  id, title: `${id} title`, project_type: 'Professional project', summary: `Summary for ${id}`,
  year: '2026', context: '', technologies: ['Python'], thumbnail: '',
  contributions: [], sections: [], evidence: [], limitations: [], ...extra,
});
const [first, second, third] = START_HERE_PROJECT_IDS;

describe('Start here', () => {
  it('lists the configured case studies in reading order, not API order', () => {
    render(<MemoryRouter><StartHere projects={[project(third), project('other'), project(first), project(second)]} /></MemoryRouter>);
    const region = screen.getByRole('region', { name: 'Start here' });
    const links = within(region).getAllByRole('link', { name: /^(?!Read case study).*title$/ });
    expect(links.map(link => link.textContent)).toEqual([`${first} title`, `${second} title`, `${third} title`]);
    expect(links[0]).toHaveAttribute('href', `/projects/${first}`);
    expect(region).toHaveTextContent('3 case studies to read first');
    expect(within(region).queryByText('other title')).not.toBeInTheDocument();
  });

  it('skips archived or missing posts and renders nothing when none remain', () => {
    const { rerender, container } = render(<MemoryRouter><StartHere projects={[project(first, { archive: true }), project(second)]} /></MemoryRouter>);
    expect(screen.getByRole('region', { name: 'Start here' })).toHaveTextContent('1 case study to read first');
    rerender(<MemoryRouter><StartHere projects={[project('other')]} /></MemoryRouter>);
    expect(container).toBeEmptyDOMElement();
  });

  it('appears above the categories on the projects page', () => {
    render(<MemoryRouter><Home projects={[project(first), project('other', { project_type: 'Academic project' })]} /></MemoryRouter>);
    const regions = screen.getAllByRole('region');
    expect(regions[0]).toHaveAccessibleName('Start here');
  });
});
