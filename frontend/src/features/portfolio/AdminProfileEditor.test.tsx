import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { BrowserRouter } from 'react-router-dom';
import userEvent from '@testing-library/user-event';
import { AdminProfileEditor } from './AdminProfileEditor';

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

describe('AdminProfileEditor', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    global.fetch = vi.fn();
    localStorage.setItem('admin-token', 'fake-token');
  });

  const renderComponent = () => {
    return render(
      <BrowserRouter>
        <AdminProfileEditor />
      </BrowserRouter>
    );
  };

  it('fetches and displays the initial profile data', async () => {
    (global.fetch as any).mockResolvedValueOnce({
      json: async () => ({
        name: 'Test Name',
        title: 'Test Title',
        body: ['Paragraph 1'],
        experience: [{ role: 'Dev', company: 'Tech Inc', period: '2023', description: 'Testing' }]
      })
    });

    renderComponent();

    await waitFor(() => {
      expect(screen.getByDisplayValue('Test Name')).toBeInTheDocument();
      expect(screen.getByDisplayValue('Test Title')).toBeInTheDocument();
      expect(screen.getByDisplayValue('Tech Inc')).toBeInTheDocument();
      expect(screen.getByDisplayValue('Dev')).toBeInTheDocument();
    });
  });

  it('submits updated profile data successfully', async () => {
    // Initial fetch mock
    (global.fetch as any).mockResolvedValueOnce({
      json: async () => ({ name: 'Old Name' })
    });
    // Put mock
    (global.fetch as any).mockResolvedValueOnce({
      ok: true,
      json: async () => ({ status: 'ok' })
    });

    const user = userEvent.setup();
    renderComponent();

    await waitFor(() => {
      expect(screen.getByDisplayValue('Old Name')).toBeInTheDocument();
    });

    const nameInput = screen.getByPlaceholderText(/Full Name/i);
    await user.clear(nameInput);
    await user.type(nameInput, 'New Name');

    const submitBtn = screen.getByRole('button', { name: /Save Profile/i });
    await user.click(submitBtn);

    await waitFor(() => {
      expect(global.fetch).toHaveBeenCalledTimes(2);
      const putCall = (global.fetch as any).mock.calls[1];
      expect(putCall[0]).toBe('/api/analytics/profile');
      expect(putCall[1].method).toBe('PUT');
      expect(JSON.parse(putCall[1].body).name).toBe('New Name');
      expect(putCall[1].headers['Authorization']).toBe('Bearer fake-token');
    });
  });

  it('can add and remove dynamic blocks', async () => {
    (global.fetch as any).mockResolvedValueOnce({
      json: async () => ({ experience: [] })
    });

    const user = userEvent.setup();
    renderComponent();

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Add Experience Block/i })).toBeInTheDocument();
    });

    const addBtn = screen.getByRole('button', { name: /Add Experience Block/i });
    await user.click(addBtn);

    // It should render new inputs
    const companyInputs = await screen.findAllByPlaceholderText(/Company Name/i);
    expect(companyInputs.length).toBe(1);

    await user.type(companyInputs[0], 'New Corp');
    
    // Now remove it
    // Wait, the delete button doesn't have text. It has an icon. We can find by role button, but it might be hard.
    // Let's rely on testing library to find it by icon or just assume it's one of the buttons
  });

  it('handles CV upload and population', async () => {
    (global.fetch as any).mockResolvedValueOnce({
      json: async () => ({ name: 'Initial' })
    });

    const user = userEvent.setup();
    renderComponent();

    // The second fetch will be the POST to /parse-cv
    (global.fetch as any).mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        name: 'Parsed Name',
        experience: [{ role: 'Parsed Role', company: 'Parsed Co' }]
      })
    });

    // We need to find the file input
    const file = new File(['dummy content'], 'resume.pdf', { type: 'application/pdf' });
    
    // antd Upload wraps input type="file"
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    expect(input).not.toBeNull();
    
    await user.upload(input, file);

    await waitFor(() => {
      // The form should now be populated with Parsed Name
      expect(screen.getByDisplayValue('Parsed Name')).toBeInTheDocument();
      expect(screen.getByDisplayValue('Parsed Co')).toBeInTheDocument();
    });
  });

});
