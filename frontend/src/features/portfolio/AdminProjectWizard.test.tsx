import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { AdminProjectWizard, type ProjectDraftPreview } from './AdminProjectWizard';

describe('AdminProjectWizard', () => {
  const sampleDraft: ProjectDraftPreview = {
    project_id: 'test-smart-logistics',
    title: 'Smart Logistics Platform',
    category: 'Professional project',
    summary: 'High-throughput warehouse automation engine.',
    body_html: '<p>The system processed 50,000 packages daily.</p>',
    technologies: ['Python', 'FastAPI', 'Kafka'],
    is_draft: true,
  };

  it('renders draft title, category, tags, and article preview body', () => {
    render(
      <AdminProjectWizard
        draft={sampleDraft}
        onApprove={async () => {}}
        onReject={() => {}}
      />
    );

    expect(screen.getAllByText('Smart Logistics Platform').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Status: Inactive Draft/)).toBeInTheDocument();
    expect(screen.getByText('The system processed 50,000 packages daily.')).toBeInTheDocument();
    expect(screen.getByText('Kafka')).toBeInTheDocument();
  });

  it('switches between tabs: Article Preview, Project Metadata, and Raw HTML', async () => {
    const user = userEvent.setup();
    render(
      <AdminProjectWizard
        draft={sampleDraft}
        onApprove={async () => {}}
        onReject={() => {}}
      />
    );

    // Switch to Project Metadata
    await user.click(screen.getByText(/Project Metadata/i));
    expect(screen.getByText('Project Metadata Specifications')).toBeInTheDocument();
    expect(screen.getAllByText('test-smart-logistics').length).toBeGreaterThanOrEqual(1);

    // Switch to Raw HTML
    await user.click(screen.getByText(/Raw HTML/i));
    expect(screen.getByText('Generated HTML Markup')).toBeInTheDocument();
    expect(screen.getByText(/<p>The system processed 50,000 packages daily.<\/p>/i)).toBeInTheDocument();
  });

  it('triggers onApprove callback when clicking Approve & Publish', async () => {
    const onApproveMock = vi.fn().mockResolvedValue(undefined);
    const user = userEvent.setup();

    render(
      <AdminProjectWizard
        draft={sampleDraft}
        onApprove={onApproveMock}
        onReject={() => {}}
      />
    );

    const approveBtn = screen.getByRole('button', { name: /Approve & Publish/i });
    await user.click(approveBtn);

    expect(onApproveMock).toHaveBeenCalledWith('test-smart-logistics');
  });

  it('triggers onReject callback when clicking Discard', async () => {
    const onRejectMock = vi.fn();
    const user = userEvent.setup();

    render(
      <AdminProjectWizard
        draft={sampleDraft}
        onApprove={async () => {}}
        onReject={onRejectMock}
      />
    );

    // Discard button has Popconfirm
    const discardBtn = screen.getByRole('button', { name: /Discard/i });
    await user.click(discardBtn);

    // Click confirm in popconfirm
    const confirmBtn = await screen.findByRole('button', { name: /Yes, Discard/i });
    await user.click(confirmBtn);

    expect(onRejectMock).toHaveBeenCalled();
  });
});
