import axios from "axios";
import { clearAuth, getToken } from "@/lib/auth";

const configuredApiUrl = process.env.NEXT_PUBLIC_API_URL?.trim();
const isProduction = process.env.NODE_ENV === "production";

export const API_CONFIGURATION_ERROR =
  isProduction && !configuredApiUrl
    ? "Backend URL is missing from this production build. Set NEXT_PUBLIC_API_URL to the deployed API URL ending in /api/v1, then rebuild the frontend."
    : null;

export const API_BASE_URL = (
  configuredApiUrl || (isProduction ? "" : "http://localhost:8000/api/v1")
).replace(/\/+$/, "");

export const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 95000,
});

api.interceptors.request.use((config) => {
  if (API_CONFIGURATION_ERROR) {
    return Promise.reject(new Error(API_CONFIGURATION_ERROR));
  }
  const token = getToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401 && typeof window !== "undefined") {
      const isAuthRoute = window.location.pathname.startsWith("/login");
      if (!isAuthRoute) {
        clearAuth();
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  }
);

export function getApiError(error: unknown, fallback = "Something went wrong."): string {
  if (API_CONFIGURATION_ERROR) return API_CONFIGURATION_ERROR;

  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      const messages = detail
        .map((item) => (typeof item?.msg === "string" ? item.msg : ""))
        .filter(Boolean);
      if (messages.length) return messages.join(" ");
    }
    if (error.code === "ECONNABORTED" || error.code === "ETIMEDOUT") {
      return "The request timed out. Please try again with a more specific question.";
    }
    if (!error.response) {
      const origin = typeof window !== "undefined" ? window.location.origin : "this frontend";
      return `Could not reach the backend. Confirm the API URL, make sure the backend is running, and allow ${origin} in backend CORS_ORIGINS.`;
    }
  }
  return fallback;
}
