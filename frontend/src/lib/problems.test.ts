/**
 * Exercise 5's tests. Skipped unless you run: make exercises
 */
import { describe, expect, it } from "vitest";

import { describeProblem, MESSAGES } from "@/lib/problems";

describe.skipIf(!process.env.RUN_EXERCISES)("exercise 5: describeProblem", () => {
  it("tells a signed-out person to sign in again", () => {
    expect(describeProblem(401)).toBe(MESSAGES.expired);
  });

  it("explains a missing permission", () => {
    expect(describeProblem(403)).toBe(MESSAGES.forbidden);
  });

  it("explains that something doesn't exist", () => {
    expect(describeProblem(404)).toBe(MESSAGES.notFound);
  });

  it.each([0, 500, 502, 503, 599])("says the service is unavailable for %i", (status) => {
    expect(describeProblem(status)).toBe(MESSAGES.unavailable);
  });

  it.each([400, 409, 422, 600])("falls back to a general message for %i", (status) => {
    expect(describeProblem(status)).toBe(MESSAGES.unknown);
  });
});
