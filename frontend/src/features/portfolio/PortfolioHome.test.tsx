import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { Home } from './Portfolio';
import type { Project } from '../../shared/api/client';

const project = (id: string, project_type?: string): Project => ({
  id, title: `${id} case study`, project_type, summary: `Summary for ${id}`,
  year: '2026', context: 'Project context', technologies: ['Python'], thumbnail: '',
  contributions: [], sections: [], evidence: [], limitations: [],
});
const projects = [project('work', 'Professional project'), project('study', 'Academic project')];
const view = (items: Project[]) => <MemoryRouter><Home projects={items} /></MemoryRouter>;

describe('Projects home categories', () => {
  it('excludes archived posts from cards, categories and counts and includes restored posts', () => {
    const archived = { ...project('hidden', 'Research'), archive: true };
    const { rerender } = render(view([...projects, archived]));
    expect(screen.queryByRole('heading', { name: 'hidden case study' })).not.toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Research' })).not.toBeInTheDocument();
    rerender(view([...projects, { ...archived, archive: false }]));
    expect(screen.getByRole('heading', { name: 'hidden case study' })).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Research' })).toHaveTextContent('1 case study');
  });

  it('places personal, then professional, then academic work regardless of API order', () => {
    render(view([...projects, project('platform', 'Personal project'), project('other', 'Research')].reverse()));
    const sections = screen.getAllByRole('region');
    expect(sections.map(section => section.getAttribute('aria-labelledby'))).toEqual([
      'category-Personal%20project', 'category-Professional%20project', 'category-Academic%20project', 'category-Research',
    ]);
    expect(screen.getByRole('heading', { level: 2, name: 'Personal Projects' })).toBeInTheDocument();
    expect(within(sections[0]).getByRole('heading', { name: 'platform case study' })).toBeInTheDocument();
    expect(within(sections[1]).getByRole('heading', { name: 'work case study' })).toBeInTheDocument();
    expect(within(sections[1]).queryByRole('heading', { name: 'study case study' })).not.toBeInTheDocument();
  });

  it('lists personal projects in their persisted order and filters them', async () => {
    const user = userEvent.setup();
    const later = { ...project('later', 'Personal project'), display_order: 1 };
    const earlier = { ...project('earlier', 'Personal project'), display_order: 0 };
    render(view([later, ...projects, earlier]));
    const personal = () => screen.getByRole('region', { name: 'Personal Projects' });
    expect(within(personal()).getAllByRole('heading').filter(el => el.textContent?.endsWith('case study')).map(el => el.textContent))
      .toEqual(['earlier case study', 'later case study']);
    await user.click(screen.getByText('Personal project', { selector: '.project-filters span' }));
    expect(screen.getAllByRole('region')).toEqual([personal()]);
  });

  it('renders the persisted category order, including after a reorder update', () => {
    const first = { ...project('first', 'Professional project'), display_order: 1 };
    const second = { ...project('second', 'Professional project'), display_order: 0 };
    const { rerender } = render(view([first, second, project('study', 'Academic project')]));
    const titles = () => within(screen.getByRole('region', { name: 'Professional Projects' })).getAllByRole('heading').filter(el => el.textContent?.endsWith('case study')).map(el => el.textContent);
    expect(titles()).toEqual(['second case study', 'first case study']);
    rerender(view([{ ...first, display_order: 0 }, { ...second, display_order: 1 }, project('study', 'Academic project')]));
    expect(titles()).toEqual(['first case study', 'second case study']);
  });

  it('keeps category filters and restores both sections with All', async () => {
    const user = userEvent.setup();
    render(view(projects));
    await user.click(screen.getByText('Academic project', { selector: '.project-filters span' }));
    expect(screen.getByRole('region', { name: 'Academic Projects' })).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Professional Projects' })).not.toBeInTheDocument();
    await user.click(screen.getByText('Professional project', { selector: '.project-filters span' }));
    expect(screen.getByRole('region', { name: 'Professional Projects' })).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Academic Projects' })).not.toBeInTheDocument();
    await user.click(screen.getByText('All', { exact: true }));
    expect(screen.getAllByRole('region')).toHaveLength(2);
  });

  it('automatically includes newly received posts according to their saved type', () => {
    const { rerender } = render(view(projects));
    rerender(view([...projects, project('new-study', 'Academic project'), project('legacy'), project('other', 'Research')]));
    const academic = screen.getByRole('region', { name: 'Academic Projects' });
    expect(within(academic).getByRole('heading', { name: 'new-study case study' })).toBeInTheDocument();
    expect(within(academic).getByRole('heading', { name: 'legacy case study' })).toBeInTheDocument();
    expect(within(academic).getByText('3 case studies')).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Research' })).toBeInTheDocument();
  });
});
