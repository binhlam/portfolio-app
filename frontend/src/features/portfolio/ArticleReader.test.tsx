import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ArticleReader } from './ArticleReader';

const IMAGE = 'https://cdn.example.com/workflow.png';
const beforeUrl = window.location.href;
beforeEach(() => window.history.replaceState({}, '', '/projects/example'));
afterEach(() => window.history.replaceState({}, '', beforeUrl));

function article() {
  return <ArticleReader>
    <h1>Engineering notes</h1>
    <img className="case-study-cover" src="https://cdn.example.com/cover.png" alt="Article cover" />
    <div className="case-byline"><img src={IMAGE} alt="Author avatar" /></div>
    <div className="article-body" dangerouslySetInnerHTML={{ __html: `
      <h2>Backend CI: migration first</h2>
      <a href="${IMAGE}" target="_blank"><img src="/thumbnail.png" alt="CI workflow" /></a>
      <h3>Validation</h3><img src="${IMAGE}" alt="Validation screenshot" />
      <p><a href="https://example.com/docs">Documentation</a></p>
    ` }} />
  </ArticleReader>;
}

describe('Public article reading interactions', () => {
  it('opens the linked full image without navigation and closes with X, restoring focus', async () => {
    const user = userEvent.setup();
    render(article());
    const trigger = screen.getByRole('button', { name: 'Enlarge image: CI workflow' });
    const image = screen.getByAltText('CI workflow');
    const event = new MouseEvent('click', { bubbles: true, cancelable: true });
    fireEvent(image, event);
    expect(event.defaultPrevented).toBe(true);
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByAltText('CI workflow')).toHaveAttribute('src', IMAGE);
    expect(window.location.pathname).toBe('/projects/example');
    expect(window.location.hash).toBe('');
    await user.click(within(dialog).getByRole('button', { name: 'Close image preview' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    await waitFor(() => expect(trigger).toHaveFocus());
    expect(screen.getByRole('heading', { name: 'Backend CI: migration first' })).toBeVisible();
  });

  it('supports keyboard activation, Escape, unlinked images and the cover', async () => {
    const user = userEvent.setup();
    render(article());
    const trigger = screen.getByRole('button', { name: 'Enlarge image: Validation screenshot' });
    trigger.focus();
    await user.keyboard('{Enter}');
    expect(await screen.findByRole('dialog')).toHaveAccessibleName('Validation screenshot');
    await user.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    await user.click(screen.getByRole('button', { name: 'Enlarge image: Article cover' }));
    expect(await screen.findByRole('dialog')).toHaveAccessibleName('Article cover');
    expect(screen.getByAltText('Author avatar')).not.toHaveAttribute('role', 'button');
    expect(screen.getByRole('link', { name: 'Documentation' })).toHaveAttribute('href', 'https://example.com/docs');
  });

  it('creates readable unique heading links, preserves existing IDs and copies the complete URL', async () => {
    const user = userEvent.setup();
    render(<ArticleReader><h1>Article title</h1><div className="article-body">
      <h2>Déploiement & CI/CD</h2><h2>Déploiement & CI/CD</h2><h3 id="existing-link">Existing section</h3>
    </div></ArticleReader>);
    expect(screen.getAllByRole('heading', { level: 2 }).map(node => node.id)).toEqual(['deploiement-ci-cd', 'deploiement-ci-cd-2']);
    expect(screen.getByRole('heading', { name: 'Existing section' })).toHaveAttribute('id', 'existing-link');
    expect(screen.getByRole('link', { name: 'Article title' })).toHaveAttribute('href', '#article-title');
    await user.click(screen.getAllByRole('button', { name: 'Copy link to Déploiement & CI/CD' })[1]);
    expect(await navigator.clipboard.readText()).toBe(`${window.location.origin}/projects/example#deploiement-ci-cd-2`);
  });

  it('wraps each article table once in a scroll frame and restores it on unmount', () => {
    const view = (status: string) => <ArticleReader contentKey="tables-v1"><div className="article-body">
      <table><tbody><tr><td>EC2 host</td></tr></tbody></table>
    </div><span>{status}</span></ArticleReader>;
    const { rerender, unmount, container } = render(view('a'));
    const table = screen.getByRole('table');
    expect(table.parentElement).toHaveClass('article-table-scroll');
    rerender(view('b'));
    expect(container.querySelectorAll('.article-table-scroll')).toHaveLength(1);
    unmount();
    expect(table.parentElement?.classList.contains('article-table-scroll')).toBe(false);
  });

  it('keeps the reading position when unrelated UI updates rerender the same article', () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    window.history.replaceState({}, '', '/projects/example#results');
    const view = (status: string) => <ArticleReader contentKey="saved-article-v1"><div className="article-body"><h2>Results</h2></div><span>{status}</span></ArticleReader>;
    const { rerender } = render(view('Chat open'));
    expect(scroll).toHaveBeenCalledTimes(1);
    rerender(view('Chat closed'));
    expect(scroll).toHaveBeenCalledTimes(1);
    expect(screen.getAllByRole('button', { name: 'Copy link to Results' })).toHaveLength(1);
  });

  it('resolves deep links after asynchronous article rendering and later hash changes', () => {
    const targets: string[] = [];
    vi.spyOn(Element.prototype, 'scrollIntoView').mockImplementation(function (this: HTMLElement) { targets.push(this.id); });
    window.history.replaceState({}, '', '/projects/example#backend-ci');
    const { rerender } = render(<ArticleReader><p>Loading article</p></ArticleReader>);
    expect(targets).toEqual([]);
    rerender(<ArticleReader><h1>Article</h1><div className="article-body"><h2>Backend CI</h2><h2>Results</h2></div></ArticleReader>);
    expect(targets).toContain('backend-ci');
    window.history.replaceState({}, '', '/projects/example#results');
    fireEvent(window, new HashChangeEvent('hashchange'));
    expect(targets.at(-1)).toBe('results');
    expect(screen.getAllByRole('button', { name: /Copy link to/ })).toHaveLength(3);
  });
});
