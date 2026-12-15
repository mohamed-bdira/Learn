import { describe, expect, it } from "vitest";

import { nowInSeconds, open, seal } from "@/lib/auth/seal";

const SECRET = "a-test-secret-that-is-at-least-32-characters";
const IN_AN_HOUR = nowInSeconds() + 3600;

describe("sealed cookies", () => {
  it("open what was sealed", async () => {
    const sealed = await seal({ email: "ana@example.com" }, SECRET, IN_AN_HOUR);

    const opened = await open<{ email: string }>(sealed, SECRET);

    expect(opened?.email).toBe("ana@example.com");
  });

  it("can't be read without the secret", async () => {
    const sealed = await seal({ email: "ana@example.com" }, SECRET, IN_AN_HOUR);

    const encrypted = sealed.split(".")[3]; // the part that carries the data
    expect(Buffer.from(encrypted, "base64url").toString()).not.toContain("ana@example.com");
  });

  it("don't open with another secret", async () => {
    const sealed = await seal({ email: "ana@example.com" }, SECRET, IN_AN_HOUR);

    expect(await open(sealed, "another-secret-that-is-also-32-characters")).toBeNull();
  });

  it("don't open once changed", async () => {
    const sealed = await seal({ email: "ana@example.com" }, SECRET, IN_AN_HOUR);
    const parts = sealed.split(".");
    parts[3] = parts[3].slice(0, -2) + (parts[3].endsWith("AA") ? "BB" : "AA"); // change the ciphertext
    const changed = parts.join(".");

    expect(await open(changed, SECRET)).toBeNull();
  });

  it("don't open after they expire", async () => {
    const sealed = await seal({ email: "ana@example.com" }, SECRET, IN_AN_HOUR);
    const twoHoursLater = new Date((IN_AN_HOUR + 3600) * 1000);

    expect(await open(sealed, SECRET, twoHoursLater)).toBeNull();
  });

  it("don't open when they are not sealed values at all", async () => {
    expect(await open("hello", SECRET)).toBeNull();
  });
});
