import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import { VisitorChatHistory } from './VisitorChatHistory';

const entry = { id: 'fixture', created_at: '2026-10-21T10:00:00Z', question: 'What did Binh build?',
  answer: '<script>Do not execute visitor text</script>', source: 'suggested', status: 'answered',
  ip_address: '192.0.2.10', country: 'Germany', project_id: 'example' };

it('shows source and network metadata, expands plain text and deletes only after confirmation', async () => {
  const fetcher = vi.fn().mockResolvedValueOnce({ ok: true, json: async () => ({ total: 1, items: [entry] }) })
    .mockResolvedValueOnce({ ok: true, status: 204 })
    .mockResolvedValueOnce({ ok: true, json: async () => ({ total: 0, items: [] }) });
  vi.stubGlobal('fetch', fetcher);
  const user = userEvent.setup();
  render(<VisitorChatHistory />);
  expect(await screen.findByText('Suggested')).toBeVisible();
  expect(screen.getByText('192.0.2.10')).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Expand row' }));
  expect(await screen.findByText(entry.answer)).toBeVisible();
  expect(document.querySelector('script')).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Delete conversation' }));
  expect(fetcher).toHaveBeenCalledTimes(1);
  await user.click(await screen.findByRole('button', { name: 'Delete', exact: true }));
  await waitFor(() => expect(fetcher).toHaveBeenCalledWith('/api/admin/visitor-chat/fixture', { method: 'DELETE' }));
  expect(await screen.findByText('No visitor conversations recorded yet.')).toBeVisible();
});

it('shows a load failure instead of suggesting an empty history is authoritative', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false }));
  render(<VisitorChatHistory />);
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load visitor conversations');
});
