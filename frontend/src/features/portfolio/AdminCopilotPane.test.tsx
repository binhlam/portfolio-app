import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { AdminCopilotPane } from './AdminCopilotPane';

describe('AdminCopilotPane', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders copilot header, welcome message, and starter prompts', () => {
    render(<AdminCopilotPane onClose={() => {}} onDraftPreview={() => {}} />);
    expect(screen.getByText('Hello, Thai Binh Lam')).toBeInTheDocument();
    expect(screen.getAllByText(/Autonomous Admin Copilot/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Draft a new project for Li & Fung/i)).toBeInTheDocument();
  });

  it('sends text command, handles draft_preview and triggers onDraftPreview callback', async () => {
    const onDraftPreviewMock = vi.fn();
    const fakeResponse = {
      trace_id: 'copilot-trace-001',
      answer: 'Created draft for LF-Logistics.',
      status: 'success',
      total_latency_ms: 1200,
      draft_preview: {
        project_id: 'lf-logistics',
        title: 'Li & Fung Logistics Modernization',
        category: 'Professional project',
        summary: 'Supply chain microservices migration',
        body_html: '<p>Detailed case study content.</p>',
        technologies: ['FastAPI', 'PostgreSQL'],
        is_draft: true,
      },
      iterations: [
        {
          step: 1,
          thought: 'Drafting project',
          tool_call: {
            id: 'call-1',
            name: 'create_draft_project',
            arguments: { title: 'Li & Fung Logistics Modernization' },
          },
          tool_result: { status: 'draft_created' },
          duration_ms: 100,
        },
      ],
    };

    global.fetch = vi.fn().mockResolvedValueOnce({
      ok: true,
      json: async () => fakeResponse,
    } as Response);

    const user = userEvent.setup();
    render(<AdminCopilotPane onClose={() => {}} onDraftPreview={onDraftPreviewMock} />);

    const input = screen.getByPlaceholderText(/Ask me anything or drop documents here/i);
    await user.type(input, 'Draft LF Logistics');
    await user.keyboard('{Enter}');

    await screen.findByText('Created draft for LF-Logistics.');
    expect(screen.getByText('copilot-trace-001')).toBeInTheDocument();
    expect(onDraftPreviewMock).toHaveBeenCalledWith(fakeResponse.draft_preview);
  });

  it('uploads document via multipart when a file is attached', async () => {
    const onDraftPreviewMock = vi.fn();
    const fakeResponse = {
      trace_id: 'copilot-upload-trace-002',
      answer: 'Synthesized document successfully.',
      status: 'success',
      total_latency_ms: 2000,
      draft_preview: {
        project_id: 'resume-project',
        title: 'Synthesized Resume Project',
        body_html: '<p>Content</p>',
      },
    };

    global.fetch = vi.fn().mockResolvedValueOnce({
      ok: true,
      json: async () => fakeResponse,
    } as Response);

    const user = userEvent.setup();
    render(<AdminCopilotPane onClose={() => {}} onDraftPreview={onDraftPreviewMock} />);

    // Create a mock file
    const file = new File(['mock docx content'], 'case-study.docx', {
      type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    });

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    expect(fileInput).not.toBeNull();
    await user.upload(fileInput, file);

    // Verify attached file chip appears
    expect(screen.getByText('case-study.docx')).toBeInTheDocument();

    // Click send
    const sendButton = screen.getAllByRole('button').find((b) => b.querySelector('.anticon-send'));
    expect(sendButton).toBeDefined();
    await user.click(sendButton!);

    await waitFor(() => {
      expect(global.fetch).toHaveBeenCalledWith(
        '/api/admin/agent/chat-upload',
        expect.objectContaining({
          method: 'POST',
          body: expect.any(FormData),
        })
      );
    });

    await screen.findByText('Synthesized document successfully.');
  });
});
