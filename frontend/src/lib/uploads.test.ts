import { describe, expect, it } from "vitest";

import { MESSAGES } from "@/lib/problems";
import { formatSize, isPending, UPLOAD_MESSAGES, uploadCode, uploadMessage } from "@/lib/uploads";

describe("uploadCode and uploadMessage", () => {
  it.each([
    [201, UPLOAD_MESSAGES.done],
    [202, UPLOAD_MESSAGES.queued],
    [400, UPLOAD_MESSAGES.empty],
    [409, UPLOAD_MESSAGES.duplicate],
    [413, UPLOAD_MESSAGES["too-big"]],
    [415, UPLOAD_MESSAGES["wrong-type"]],
  ])("turns status %i into its message", (status, message) => {
    expect(uploadMessage(uploadCode(status))).toBe(message);
  });

  it("uses the general messages for other failures", () => {
    expect(uploadCode(403)).toBe("failed-403");
    expect(uploadMessage("failed-403")).toBe(MESSAGES.forbidden);
    expect(uploadMessage("failed-0")).toBe(MESSAGES.unavailable);
  });

  it("shows nothing for a missing or made-up code", () => {
    expect(uploadMessage(undefined)).toBeUndefined();
    expect(uploadMessage("<script>")).toBeUndefined();
    expect(uploadMessage("failed-")).toBeUndefined();
    expect(uploadMessage("toString")).toBeUndefined();
  });
});

describe("formatSize", () => {
  it.each([
    [512, "512 B"],
    [2048, "2.0 KB"],
    [1_500_000, "1.4 MB"],
  ])("formats %i bytes as %s", (bytes, text) => {
    expect(formatSize(bytes)).toBe(text);
  });
});

describe("isPending", () => {
  it("is true while the worker hasn't finished", () => {
    expect(isPending("uploaded")).toBe(true);
    expect(isPending("processing")).toBe(true);
    expect(isPending("ready")).toBe(false);
    expect(isPending("failed")).toBe(false);
  });
});
