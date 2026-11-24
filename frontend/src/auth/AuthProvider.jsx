import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { api, configureAuthHandlers, ensureCsrf, refreshSession, setAccessToken } from '../api/client';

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
  }
  return bootstrapPromise;
}

export function AuthProvider({ children }) {
  // status: 'loading' | 'authenticated' | 'anonymous'
  const [state, setState] = useState({ status: 'loading', user: null });
  const queryClient = useQueryClient();

  const clearSession = useCallback(() => {
    setAccessToken(null);
    queryClient.clear();
    setState({ status: 'anonymous', user: null });
  }, [queryClient]);

  const startSession = useCallback((access, user) => {
    setAccessToken(access);
    setState({ status: 'authenticated', user });
  }, []);

  useEffect(() => {
    configureAuthHandlers({
      onRefreshed: (user) => setState((prev) => (prev.status === 'loading' ? prev : { status: 'authenticated', user })),
      onAuthFailure: clearSession,
      onPasswordChangeRequired: () =>
        setState((prev) => (prev.user ? { ...prev, user: { ...prev.user, must_change_password: true } } : prev)),
    });
  }, [clearSession]);

  useEffect(() => {
    let active = true;
    bootstrapSession()
      .then((user) => active && setState({ status: 'authenticated', user }))
      .catch(() => {
        // No session yet, so the cache holds no user data. Do NOT queryClient.clear() here: it would
        // silently cancel queries already in flight (e.g. the public Careers jobs list), leaving
        // them stuck in the loading state until something else re-renders the page.
        if (!active) return;
        setAccessToken(null);
        setState({ status: 'anonymous', user: null });
      });
    return () => {
      active = false;
    };
  }, []);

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
    () => ({ ...state, login, logout, changePassword }),
    [state, login, logout, changePassword],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside <AuthProvider>');
  return context;
}
