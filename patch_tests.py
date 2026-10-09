with open("frontend/src/features/portfolio/AdminProfileEditor.test.tsx", "r") as f:
    content = f.read()

test_code = """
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
"""

# Insert before the last });
content = content.replace("});\nEOF", test_code + "\n});\nEOF")
if "handles CV upload" not in content:
    lines = content.split('\n')
    lines.insert(-2, test_code)
    content = '\n'.join(lines)

with open("frontend/src/features/portfolio/AdminProfileEditor.test.tsx", "w") as f:
    f.write(content)
