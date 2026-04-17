/**
 * Cognito Hosted UI authentication helpers.
 *
 * Reads configuration from Vite environment variables:
 *   VITE_COGNITO_DOMAIN   – Cognito hosted UI domain (e.g. https://myapp.auth.us-east-1.amazoncognito.com)
 *   VITE_COGNITO_CLIENT_ID – Cognito User Pool App Client ID
 *   VITE_REDIRECT_URI      – OAuth redirect URI (e.g. http://localhost:3000)
 */

const COGNITO_DOMAIN = import.meta.env.VITE_COGNITO_DOMAIN || '';
const CLIENT_ID = import.meta.env.VITE_COGNITO_CLIENT_ID || '';
const REDIRECT_URI = import.meta.env.VITE_REDIRECT_URI || window.location.origin;

const TOKEN_KEY = 'id_token';

/**
 * Redirect the user to the Cognito Hosted UI sign-in page.
 */
export function login() {
  const params = new URLSearchParams({
    response_type: 'token',
    client_id: CLIENT_ID,
    redirect_uri: REDIRECT_URI,
    scope: 'openid email profile',
  });

  window.location.assign(`${COGNITO_DOMAIN}/login?${params.toString()}`);
}

/**
 * Clear the session and redirect to the Cognito logout endpoint.
 */
export function logout() {
  sessionStorage.removeItem(TOKEN_KEY);

  const params = new URLSearchParams({
    client_id: CLIENT_ID,
    logout_uri: REDIRECT_URI,
  });

  window.location.assign(`${COGNITO_DOMAIN}/logout?${params.toString()}`);
}

/**
 * Retrieve the stored ID token from sessionStorage.
 * @returns {string|null} The ID token, or null if not present.
 */
export function getToken() {
  return sessionStorage.getItem(TOKEN_KEY);
}

/**
 * Decode the payload of a JWT without verifying the signature.
 * @param {string} token – A JWT string.
 * @returns {object|null} The decoded payload, or null on failure.
 */
function decodeJwtPayload(token) {
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return null;
    const payload = parts[1];
    // Base64url → Base64 → JSON
    const base64 = payload.replace(/-/g, '+').replace(/_/g, '/');
    const json = atob(base64);
    return JSON.parse(json);
  } catch {
    return null;
  }
}

/**
 * Check whether the user holds a valid, non-expired ID token.
 * @returns {boolean}
 */
export function isAuthenticated() {
  const token = getToken();
  if (!token) return false;

  const payload = decodeJwtPayload(token);
  if (!payload || typeof payload.exp !== 'number') return false;

  // exp is in seconds; Date.now() is in milliseconds
  return Date.now() < payload.exp * 1000;
}

/**
 * Parse the ID token from the URL hash fragment after a Cognito redirect
 * (implicit grant flow) and store it in sessionStorage.
 *
 * Expected fragment format: #id_token=<jwt>&token_type=Bearer&expires_in=3600
 *
 * @returns {boolean} true if a token was successfully extracted and stored.
 */
export function handleCallback() {
  const hash = window.location.hash;
  if (!hash || hash.length < 2) return false;

  // Strip the leading '#' and parse as query params
  const params = new URLSearchParams(hash.substring(1));
  const idToken = params.get('id_token');

  if (!idToken) return false;

  sessionStorage.setItem(TOKEN_KEY, idToken);

  // Clean the hash from the URL so the token isn't visible / bookmarkable
  window.history.replaceState(null, '', window.location.pathname + window.location.search);

  return true;
}
