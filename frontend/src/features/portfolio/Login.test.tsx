import { render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Login } from './Portfolio';

vi.mock('@react-oauth/google', () => ({
  GoogleOAuthProvider: ({ clientId, children }: { clientId: string; children: React.ReactNode }) => (
    <div data-testid="google-client-id" data-client-id={clientId}>{children}</div>
  ),
  GoogleLogin: () => <button>Google sign-in</button>,
}));

describe('runtime login configuration', () => {
  afterEach(() => vi.unstubAllEnvs());
  beforeEach(() => vi.stubEnv('VITE_GOOGLE_CLIENT_ID', 'stale-build.apps.googleusercontent.com'));

  it('uses the current backend client ID rather than a value bundled at build time', async () => {
    const fetcher = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      dev_login: false, google_client_id: 'current.apps.googleusercontent.com',
    }), { status: 200 }));
    vi.stubGlobal('fetch', fetcher);
    const view = render(<Login />);
    expect(await screen.findByTestId('google-client-id')).toHaveAttribute('data-client-id', 'current.apps.googleusercontent.com');
    expect(fetcher).toHaveBeenCalledWith('/api/analytics/login-options', expect.objectContaining({ cache: 'no-store' }));
    view.unmount();
    fetcher.mockResolvedValue(new Response(JSON.stringify({ dev_login: false, google_client_id: 'updated.apps.googleusercontent.com' })));
    render(<Login />);
    expect(await screen.findByTestId('google-client-id')).toHaveAttribute('data-client-id', 'updated.apps.googleusercontent.com');
  });

  it('does not initialize Google before configuration is available', async () => {
    let finish!: (value: Response) => void;
    vi.stubGlobal('fetch', vi.fn().mockReturnValue(new Promise<Response>(resolve => { finish = resolve; })));
    render(<Login />);
    expect(screen.queryByTestId('google-client-id')).not.toBeInTheDocument();
    finish(new Response(JSON.stringify({ dev_login: false, google_client_id: 'current.apps.googleusercontent.com' })));
    await screen.findByRole('button', { name: 'Google sign-in' });
  });

  it('shows a configuration error rather than using a stale build fallback', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{}', { status: 503 })));
    render(<Login />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Sign-in settings could not be loaded');
    expect(screen.queryByTestId('google-client-id')).not.toBeInTheDocument();
  });

  it('supports local development sign-in without a Google client ID', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ dev_login: true, google_client_id: '' }))));
    render(<Login />);
    await screen.findByRole('button', { name: 'Enter Admin Portal' });
    expect(screen.queryByTestId('google-client-id')).not.toBeInTheDocument();
  });

  it('reports an empty Google configuration without loading the SDK', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ dev_login: false, google_client_id: '' }))));
    render(<Login />);
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Google sign-in is not configured'));
    expect(screen.queryByRole('button', { name: 'Google sign-in' })).not.toBeInTheDocument();
  });
});
