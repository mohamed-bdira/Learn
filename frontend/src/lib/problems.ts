/**
 * Turn a failed API call into a message a person understands.
 *
 * Exercise 5: docs/learning/phase-1.md, step 1.5.
 */

export const MESSAGES = {
  expired: "Your session has expired. Please sign in again.",
  forbidden: "You don't have permission to do this.",
  notFound: "We couldn't find what you were looking for.",
  unavailable: "The service isn't available right now. Please try again in a moment.",
  unknown: "Something went wrong.",
} as const;

/**
 * Pick the message for an HTTP status code:
 * - 401: expired
 * - 403: forbidden
 * - 404: notFound
 * - 0 (no answer at all) or any status from 500 to 599: unavailable
 * - anything else: unknown
 */
export function describeProblem(status: number): string {
  if (status === 401) {
    return MESSAGES.expired;
  }
  if (status === 403) {
    return MESSAGES.forbidden;
  }
  if (status === 404) {
    return MESSAGES.notFound;
  }
  if (status === 0 || (status >= 500 && status <= 599)) {
    return MESSAGES.unavailable;
  }
  return MESSAGES.unknown;
}
