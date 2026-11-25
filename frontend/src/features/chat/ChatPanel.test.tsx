import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ChatPanel } from './ChatPanel';
import { ApiError, request, type Health } from '../../shared/api/client';

vi.mock('../../shared/api/client', async importOriginal => ({
  ...await importOriginal<typeof import('../../shared/api/client')>(), request: vi.fn(),
}));
const health: Health = { status: 'ok', database: 'connected', project_count: 1, chat: 'configured', model: 'claude-test', mcp_transport: 'in-process' };
const response = {
  request_id: '1', answer: 'Binh designed an n8n workflow in a team project.', status: 'answered',
  sources: [{ title: 'AI Workflow', url: '/projects/ai-data-dimensional-modeling' }],
  trace: [{ step: 'tool_call', label: 'MCP client called get_project', elapsed_ms: 16, data: { name: 'get_project' } }],
};

function setup(config = health) {
  const refresh = vi.fn();
  render(<MemoryRouter><ChatPanel projectId="ai-data-dimensional-modeling" health={config} onRefresh={refresh} /></MemoryRouter>);
  return { user: userEvent.setup(), refresh };
}

describe('project chat', () => {
  it('submits the selected project and displays answer, source, and actual trace', async () => {
    vi.mocked(request).mockResolvedValueOnce(response);
    const { user } = setup();
    await user.click(screen.getByRole('button', { name: /What was the main challenge/ }));
    await user.click(screen.getByRole('button', { name: 'Send question' }));
    await screen.findByText(response.answer);
    expect(vi.mocked(request).mock.calls.at(-1)?.[1]?.body).toBe(JSON.stringify({ question: 'What was the main challenge in this project, and how did Binh address it?', project_id: 'ai-data-dimensional-modeling', source: 'suggested' }));
    expect(screen.getByRole('link', { name: /Read the source/ })).toHaveAttribute('href', response.sources[0].url);
    await user.click(screen.getByText(/View MCP trace/));
    expect(await screen.findByText('MCP client called get_project')).toBeVisible();
  });

  it('shows provider errors without presenting a generated answer and permits retry', async () => {
    vi.mocked(request).mockRejectedValueOnce(new ApiError('Claude is rate limited right now.', 'quota_exceeded'));
    vi.mocked(request).mockResolvedValueOnce(response);
    const { user } = setup();
    await user.type(screen.getByLabelText('Your question about this project'), 'Explain this project');
    await user.click(screen.getByRole('button', { name: 'Send question' }));
    expect(await screen.findByText('Claude is rate limited right now.')).toBeVisible();
    expect(screen.queryByText(response.answer)).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText(response.answer)).toBeVisible();
    expect(JSON.parse(String(vi.mocked(request).mock.calls.at(-1)?.[1]?.body)).source).toBe('typed');
  });

  it('classifies an edited suggestion as typed', async () => {
    vi.mocked(request).mockResolvedValueOnce(response);
    const { user } = setup();
    await user.click(screen.getByRole('button', { name: /What was the main challenge/ }));
    await user.type(screen.getByLabelText('Your question about this project'), ' Please explain.');
    await user.click(screen.getByRole('button', { name: 'Send question' }));
    await screen.findByText(response.answer);
    expect(JSON.parse(String(vi.mocked(request).mock.calls.at(-1)?.[1]?.body)).source).toBe('typed');
  });

  it('handles missing setup and refresh without inventing model availability', async () => {
    const { user, refresh } = setup({ ...health, chat: 'missing_api_key' });
    expect(screen.getByText('Chat is not connected yet.')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Check connection' }));
    expect(refresh).toHaveBeenCalledOnce();
  });

  it('sends on Enter and leaves Shift+Enter as a newline', async () => {
    vi.mocked(request).mockResolvedValueOnce(response);
    const { user } = setup();
    const input = screen.getByLabelText('Your question about this project');
    await user.type(input, 'What did Binh build?{Shift>}{Enter}{/Shift}');
    expect(input).toHaveValue('What did Binh build?\n');
    await user.keyboard('{Enter}');
    await waitFor(() => expect(screen.getByText(response.answer)).toBeVisible());
  });
});

