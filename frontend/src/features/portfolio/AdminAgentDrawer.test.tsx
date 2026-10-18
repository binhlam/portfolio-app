import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { AdminAgentDrawer } from './AdminAgentDrawer';

describe('AdminAgentDrawer', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders welcome message and starter action chips', () => {
    render(<AdminAgentDrawer open={true} onClose={() => {}} />);
    expect(screen.getAllByText(/Autonomous Admin AI Agent/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('Archive tiki-warehouse-operations and confirm')).toBeInTheDocument();
  });

  it('sends user command, receives response, and renders execution trace', async () => {
    const fakeResponse = {
      trace_id: 'agent-trace-success123',
      answer: 'Draft project successfully created and archived tiki.',
      status: 'success',
      total_latency_ms: 850,
      iterations: [
        {
          step: 1,
          thought: 'Archiving tiki-warehouse-operations',
          tool_call: {
            id: 'call-1',
            name: 'toggle_archive_project',
            arguments: { project_id: 'tiki', is_archived: true },
          },
          tool_result: { status: 'success' },
          duration_ms: 45,
        },
      ],
    };

    global.fetch = vi.fn().mockResolvedValueOnce({
      ok: true,
      json: async () => fakeResponse,
    } as Response);

    const user = userEvent.setup();
    render(<AdminAgentDrawer open={true} onClose={() => {}} />);

    const input = screen.getByPlaceholderText(/Command the Admin Agent/i);
    await user.type(input, 'Archive tiki and draft new project');
    await user.click(screen.getByRole('button', { name: /Send/i }));

    await screen.findByText('Draft project successfully created and archived tiki.');
    expect(screen.getByText('agent-trace-success123')).toBeInTheDocument();
    expect(screen.getByText(/Execution Trace \(1 steps, 850ms\)/i)).toBeInTheDocument();
  });

  it('displays error alert with Reference ID and copy button on failure', async () => {
    const errorResponse = {
      detail: {
        code: 'agent_execution_error',
        message: 'Database mutation failed.',
        trace_id: 'agent-trace-err999',
      },
    };

    global.fetch = vi.fn().mockResolvedValueOnce({
      ok: false,
      status: 500,
      json: async () => errorResponse,
    } as Response);

    const user = userEvent.setup();
    render(<AdminAgentDrawer open={true} onClose={() => {}} />);

    const input = screen.getByPlaceholderText(/Command the Admin Agent/i);
    await user.type(input, 'Invalid command');
    await user.click(screen.getByRole('button', { name: /Send/i }));

    await screen.findByText(/Database mutation failed\./);
    expect(screen.getByText('agent-trace-err999')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Copy/i })).toBeInTheDocument();
  });
});
