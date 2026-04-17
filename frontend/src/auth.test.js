import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

// ---------------------------------------------------------------------------
// We need to mock import.meta.env before importing auth.js.
// Vitest exposes import.meta.env as a writable object, but the module reads
// the values at import time, so we set them before the dynamic import.
// ---------------------------------------------------------------------------

describe('auth helpers', () => {
  const COGNITO_DOMAIN = 'https://test.auth.us-east-1.amazoncognito.com';
  const CLIENT_ID = 'test-client-id';
  const REDIRECT_URI = 'http://localhost:3000';

  let auth;
  let assignMock;
  let originalLocation;

  beforeEach(async () => {
    // Reset sessionStorage
    sessionStorage.clear();

    // Mock window.location.assign — jsdom marks it non-configurable,
    // so we replace the whole location object.
    assignMock = vi.fn();
    originalLocation = window.location;
    delete window.location;
    window.location = {
      ...originalLocation,
      assign: assignMock,
      hash: '',
      pathname: '/',
      search: '',
      origin: 'http://localhost:3000',
    };
    window.history.replaceState = vi.fn();

    // Set env vars that auth.js reads at module level
    import.meta.env.VITE_COGNITO_DOMAIN = COGNITO_DOMAIN;
    import.meta.env.VITE_COGNITO_CLIENT_ID = CLIENT_ID;
    import.meta.env.VITE_REDIRECT_URI = REDIRECT_URI;

    // Dynamically import so module-level reads pick up the env vars
    vi.resetModules();
    auth = await import('./auth.js');
  });

  afterEach(() => {
    window.location = originalLocation;
    vi.restoreAllMocks();
  });

  // ---- Helper: build a fake JWT with a given exp ----
  function fakeJwt(payload) {
    const header = btoa(JSON.stringify({ alg: 'RS256', typ: 'JWT' }));
    const body = btoa(JSON.stringify(payload));
    return `${header}.${body}.fake-signature`;
  }

  // ---- getToken / sessionStorage ----
  describe('getToken', () => {
    it('returns null when no token is stored', () => {
      expect(auth.getToken()).toBeNull();
    });

    it('returns the stored token', () => {
      sessionStorage.setItem('id_token', 'my-token');
      expect(auth.getToken()).toBe('my-token');
    });
  });

  // ---- isAuthenticated ----
  describe('isAuthenticated', () => {
    it('returns false when no token exists', () => {
      expect(auth.isAuthenticated()).toBe(false);
    });

    it('returns true for a non-expired token', () => {
      const futureExp = Math.floor(Date.now() / 1000) + 3600; // 1 hour from now
      sessionStorage.setItem('id_token', fakeJwt({ sub: 'u1', exp: futureExp }));
      expect(auth.isAuthenticated()).toBe(true);
    });

    it('returns false for an expired token', () => {
      const pastExp = Math.floor(Date.now() / 1000) - 60; // 1 minute ago
      sessionStorage.setItem('id_token', fakeJwt({ sub: 'u1', exp: pastExp }));
      expect(auth.isAuthenticated()).toBe(false);
    });

    it('returns false for a malformed token', () => {
      sessionStorage.setItem('id_token', 'not-a-jwt');
      expect(auth.isAuthenticated()).toBe(false);
    });

    it('returns false when payload has no exp field', () => {
      sessionStorage.setItem('id_token', fakeJwt({ sub: 'u1' }));
      expect(auth.isAuthenticated()).toBe(false);
    });
  });

  // ---- handleCallback ----
  describe('handleCallback', () => {
    it('returns false when there is no hash fragment', () => {
      window.location.hash = '';
      expect(auth.handleCallback()).toBe(false);
      expect(sessionStorage.getItem('id_token')).toBeNull();
    });

    it('extracts and stores the id_token from the hash', () => {
      const token = fakeJwt({ sub: 'u1', exp: 9999999999 });
      window.location.hash = `#id_token=${token}&token_type=Bearer&expires_in=3600`;

      expect(auth.handleCallback()).toBe(true);
      expect(sessionStorage.getItem('id_token')).toBe(token);
    });

    it('returns false when hash has no id_token param', () => {
      window.location.hash = '#token_type=Bearer&expires_in=3600';
      expect(auth.handleCallback()).toBe(false);
    });
  });

  // ---- login ----
  describe('login', () => {
    it('redirects to the Cognito Hosted UI with correct params', () => {
      auth.login();

      expect(assignMock).toHaveBeenCalledTimes(1);
      const url = new URL(assignMock.mock.calls[0][0]);
      expect(url.origin + url.pathname).toBe(`${COGNITO_DOMAIN}/login`);
      expect(url.searchParams.get('response_type')).toBe('token');
      expect(url.searchParams.get('client_id')).toBe(CLIENT_ID);
      expect(url.searchParams.get('redirect_uri')).toBe(REDIRECT_URI);
      expect(url.searchParams.get('scope')).toBe('openid email profile');
    });
  });

  // ---- logout ----
  describe('logout', () => {
    it('clears sessionStorage and redirects to Cognito logout', () => {
      sessionStorage.setItem('id_token', 'some-token');

      auth.logout();

      expect(sessionStorage.getItem('id_token')).toBeNull();
      expect(assignMock).toHaveBeenCalledTimes(1);
      const url = new URL(assignMock.mock.calls[0][0]);
      expect(url.origin + url.pathname).toBe(`${COGNITO_DOMAIN}/logout`);
      expect(url.searchParams.get('client_id')).toBe(CLIENT_ID);
      expect(url.searchParams.get('logout_uri')).toBe(REDIRECT_URI);
    });
  });
});
