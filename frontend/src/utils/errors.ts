import { isAxiosError } from "axios";

/** The server didn't accept the API key saved in this browser. */
export function isApiKeyRejected(error: unknown): boolean {
  return isAxiosError(error) && error.response?.status === 401;
}

/** The API's error message, if it sent one. */
export function apiErrorMessage(error: unknown, fallback: string): string {
  if (isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    // FastAPI validation errors are a list.
    if (Array.isArray(detail) && typeof detail[0]?.msg === "string") {
      return detail[0].msg;
    }
  }
  return fallback;
}
