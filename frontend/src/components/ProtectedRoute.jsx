import { useEffect, useState } from 'react';
import { isAuthenticated, handleCallback, login } from '../auth';

/**
 * Wraps children in an authentication gate.
 * - If the URL contains a hash fragment (Cognito callback), attempts to extract the token.
 * - If the user is authenticated, renders children.
 * - Otherwise redirects to the Cognito Hosted UI.
 */
export default function ProtectedRoute({ children }) {
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    // If the URL has a hash fragment, try to handle the Cognito callback
    if (window.location.hash) {
      handleCallback();
    }

    if (!isAuthenticated()) {
      login();
      return;
    }

    setChecking(false);
  }, []);

  if (checking) {
    return (
      <div className="flex items-center justify-center min-h-screen bg-gray-50">
        <p className="text-gray-500 text-sm">Authenticating…</p>
      </div>
    );
  }

  return children;
}
