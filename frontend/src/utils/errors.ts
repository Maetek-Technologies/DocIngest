import { isAxiosError } from "axios";

/** The server didn't accept the API key saved in this browser. */
export function isApiKeyRejected(error: unknown): boolean {
  return isAxiosError(error) && error.response?.status === 401;
}
