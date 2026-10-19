import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { AdminMessage } from './AdminMessage';

describe('Admin Agent reply formatting', () => {
  it('renders headings, emphasis, lists and inline identifiers without raw Markdown markers', () => {
    const { container } = render(<AdminMessage text={'### Draft summary\n\nI prepared **your article** for review.\n\n- **Status:** Draft\n- **ID:** `reviewed-post`\n\nReview it before approving.'} />);
    expect(screen.getByRole('heading', { name: 'Draft summary' })).toBeVisible();
    expect(screen.getAllByRole('listitem')).toHaveLength(2);
    expect(container.querySelector('strong')).toHaveTextContent('your article');
    expect(container.querySelector('code')).toHaveTextContent('reviewed-post');
    expect(container.textContent).not.toMatch(/###|\*\*|`/);
  });
  it('retains code, tables and readable safe links', () => {
    const { container } = render(<AdminMessage text={'```sql\nSELECT 1;\n```\n\n| Field | Value |\n| --- | --- |\n| Status | Draft |\n\n[View article](https://cdn.example.test/article)'} />);
    expect(container.querySelector('pre code')).toHaveTextContent('SELECT 1;');
    expect(screen.getByRole('table')).toHaveTextContent('StatusDraft');
    expect(screen.getByRole('link', { name: 'View article' })).toHaveAttribute('rel', 'noopener noreferrer');
  });
  it('does not execute raw HTML, script links or remote image requests', () => {
    const { container } = render(<AdminMessage text={'<script>alert(1)</script>\n\n<img src="https://tracker.example.test/pixel">\n\n![tracking](https://tracker.example.test/remote)\n\n[unsafe](javascript:alert%281%29)\n\nSafe paragraph.'} />);
    expect(container.querySelector('script, img')).toBeNull();
    expect(screen.queryByRole('link', { name: 'unsafe' })).not.toBeInTheDocument();
    expect(screen.getByText('Safe paragraph.')).toBeVisible();
  });
});
