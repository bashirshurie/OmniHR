import axios from 'axios';
import { isTransientError, normalizeError } from './errors';

/*
 * Access token: in memory only (D-04), never localStorage/sessionStorage.
 * Refresh token: httpOnly cookie on /api/v1/auth/, sent by the browser.
 * Cookie-authenticated endpoints get X-CSRFToken and no Bearer header.
 */
let accessToken = null;

export function setAccessToken(token) {
  accessToken = token || null;
}

const handlers = {
  onRefreshed: () => {},
  onAuthFailure: () => {},
  onPasswordChangeRequired: () => {},
};

/** Called by AuthProvider so the client can tell React about session changes. */
export function configureAuthHandlers(next) {
  Object.assign(handlers, next);
}

const COOKIE_AUTH_PATHS = ['auth/csrf/', 'auth/login/', 'auth/refresh/', 'auth/logout/'];

function isCookieAuthPath(url = '') {
  const path = url.replace(/^\/?(api\/v1\/)?/, '');
  return COOKIE_AUTH_PATHS.includes(path);
}

function readCookie(name) {
  const match = document.cookie.split('; ').find((row) => row.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : null;
}

export const api = axios.create({
  baseURL: '/api/v1/',
  withCredentials: true,
  headers: { Accept: 'application/json' },
  // Repeated keys for arrays (?role=A&role=B), the form django-filter expects — not role[]=A.
  paramsSerializer: { indexes: null },
});

api.interceptors.request.use((config) => {
  if (isCookieAuthPath(config.url)) {
    delete config.headers.Authorization;
    if ((config.method || 'get').toLowerCase() !== 'get') {
      const csrf = readCookie('csrftoken');
      if (csrf) config.headers['X-CSRFToken'] = csrf;
    }
  } else if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`;
  }
  return config;
});

/** Make sure the csrftoken cookie exists before a cookie-authenticated POST. */
export async function ensureCsrf() {
  if (!readCookie('csrftoken')) await api.get('auth/csrf/');
}

let refreshPromise = null;

/**
 * POST auth/refresh/ once; concurrent callers share the same request
 * (the refresh token rotates, so two parallel refreshes would race).
 */
export function refreshSession() {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      await ensureCsrf();
      const { data } = await api.post('auth/refresh/');
      setAccessToken(data.access);
      handlers.onRefreshed(data.user);
      return data;
    })().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    if (axios.isCancel(error)) return Promise.reject(error);

    const config = error.config;
    const status = error.response?.status;

    // 401 on a Bearer request → refresh once and retry; if that fails → back to login.
    if (status === 401 && config && !config._retried && !isCookieAuthPath(config.url)) {
      config._retried = true;
      try {
        await refreshSession();
        return api(config);
      } catch (refreshError) {
        // Server unreachable / restarting / throttled: keep the session and report the outage instead.
        const reason = normalizeError(refreshError);
        if (isTransientError(reason)) return Promise.reject(reason);
        setAccessToken(null);
        handlers.onAuthFailure();
        return Promise.reject(normalizeError(error));
      }
    }

    const apiError = normalizeError(error);
    if (status === 403 && apiError.code === 'password_change_required') {
      handlers.onPasswordChangeRequired();
    }
    return Promise.reject(apiError);
  },
);
