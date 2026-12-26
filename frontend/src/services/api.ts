import axios from 'axios';

/**
 * Prepared Axios instance for the FastAPI backend.
 * Set VITE_API_BASE_URL in .env (see .env.example). Until it is set,
 * service calls throw a friendly "backend not configured" error and the UI
 * falls back to synthetic demonstration data.
 */

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '';

export const isBackendConfigured = () => API_BASE_URL.length > 0;

const api = axios.create({
  baseURL: API_BASE_URL || undefined,
  timeout: 30000,
});

api.interceptors.request.use((config) => {
  if (!isBackendConfigured()) {
    return Promise.reject(new Error('BACKEND_NOT_CONFIGURED'));
  }
  return config;
});

export class ApiError extends Error {
  status?: number;
  constructor(message: string, status?: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

export function normalizeError(err: unknown): ApiError {
  if (err instanceof Error && err.message === 'BACKEND_NOT_CONFIGURED') {
    return new ApiError('Backend not configured \u2014 running in demonstration mode with synthetic data.');
  }
  if (axios.isAxiosError(err)) {
    if (err.response) {
      const detail = (err.response.data as { detail?: unknown } | undefined)?.detail;
      return new ApiError(
        typeof detail === 'string' ? detail : `Request failed with status ${err.response.status}.`,
        err.response.status,
      );
    }
    return new ApiError('Cannot reach the analysis backend. Check your connection and try again.');
  }
  return new ApiError('An unexpected error occurred.');
}

export default api;
