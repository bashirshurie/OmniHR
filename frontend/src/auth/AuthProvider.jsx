import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { api, configureAuthHandlers, ensureCsrf, refreshSession, setAccessToken } from '../api/client';
import { isTransientError } from '../api/errors';

const AuthContext = createContext(null);

/*
 * Page-load bootstrap: GET auth/csrf/ → POST auth/refresh/ → GET me/.
 * Module-level so React StrictMode's double effect cannot fire two refreshes
 * (the refresh token rotates; a second refresh with the old cookie would fail).
 */
let bootstrapPromise = null;
function bootstrapSession() {
  if (!bootstrapPromise) {
    bootstrapPromise = (async () => {
      await api.get('auth/csrf/');
      await refreshSession();
      const { data } = await api.get('me/');
      return data;
    })();
    // A failed attempt may be retried (server briefly unreachable), so do not memoise the rejection.
    bootstrapPromise.catch(() => {
      bootstrapPromise = null;
    });
  }
  return bootstrapPromise;
}

/** Backoff while the server is unreachable: 1 s, 2 s, 4 s, 8 s, then every 15 s (or Retry-After, max 60 s). */
function retryDelay(attempt, error) {
  if (Number.isFinite(error?.retryAfter) && error.retryAfter > 0) return Math.min(error.retryAfter, 60) * 1000;
  return Math.min(1000 * 2 ** attempt, 15000);
}

export function AuthProvider({ children }) {
  // status: 'loading' | 'authenticated' | 'anonymous'
  // bootError: set while 'loading' when the server could not be reached; the bootstrap keeps retrying.
  const [state, setState] = useState({ status: 'loading', user: null, bootError: null });
  const retryNowRef = useRef(() => {});
  const queryClient = useQueryClient();

  const clearSession = useCallback(() => {
    setAccessToken(null);
    queryClient.clear();
    setState({ status: 'anonymous', user: null, bootError: null });
  }, [queryClient]);

  const startSession = useCallback((access, user) => {
    setAccessToken(access);
    setState({ status: 'authenticated', user, bootError: null });
  }, []);

  useEffect(() => {
    configureAuthHandlers({
      onRefreshed: (user) =>
        setState((prev) => (prev.status === 'loading' ? prev : { status: 'authenticated', user, bootError: null })),
      onAuthFailure: clearSession,
      onPasswordChangeRequired: () =>
        setState((prev) => (prev.user ? { ...prev, user: { ...prev.user, must_change_password: true } } : prev)),
    });
  }, [clearSession]);

  useEffect(() => {
    let active = true;
    let timer = null;
    let attempt = 0;
    let pending = false;

    function run() {
      if (pending) return; // "Try again" while an attempt is still in flight
      pending = true;
      clearTimeout(timer);
      bootstrapSession()
        .then((user) => active && setState({ status: 'authenticated', user, bootError: null }))
        .catch((error) => {
          pending = false;
          if (!active) return;
          // Unreachable / 5xx / throttled says nothing about the session: keep the refresh cookie
          // and try again, instead of sending a signed-in user to the login page.
          if (isTransientError(error)) {
            setState((prev) => ({ ...prev, bootError: error }));
            timer = setTimeout(run, retryDelay(attempt, error));
            attempt += 1;
            return;
          }
          // A real answer (401 no/invalid refresh token, 403 CSRF): not signed in.
          // No session yet, so the cache holds no user data. Do NOT queryClient.clear() here: it would
          // silently cancel queries already in flight (e.g. the public Careers jobs list), leaving
          // them stuck in the loading state until something else re-renders the page.
          setAccessToken(null);
          setState({ status: 'anonymous', user: null, bootError: null });
        });
    }

    retryNowRef.current = () => {
      attempt = 0;
      run();
    };
    run();
    return () => {
      active = false;
      clearTimeout(timer);
      retryNowRef.current = () => {};
    };
  }, []);

  const retryBootstrap = useCallback(() => retryNowRef.current(), []);

  const login = useCallback(
    async (email, password) => {
      const { data } = await api.post('auth/login/', { email, password });
      queryClient.clear();
      startSession(data.access, data.user);
      return data.user;
    },
    [queryClient, startSession],
  );

  const logout = useCallback(async () => {
    try {
      await ensureCsrf();
      await api.post('auth/logout/');
    } catch {
      // The local session is cleared either way.
    } finally {
      clearSession();
    }
  }, [clearSession]);

  const changePassword = useCallback(
    async (values) => {
      const { data } = await api.post('auth/change-password/', values);
      startSession(data.access, data.user);
      return data.user;
    },
    [startSession],
  );

  const value = useMemo(
    () => ({ ...state, login, logout, changePassword, retryBootstrap }),
    [state, login, logout, changePassword, retryBootstrap],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside <AuthProvider>');
  return context;
}
