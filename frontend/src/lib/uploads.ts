/**
 * After an upload, the website goes back to the workspace page with a short
 * code in the address (?upload=too-big). These are the messages for each code.
 */
import type { DocumentInfo } from "@/lib/api";
import { describeProblem } from "@/lib/problems";

export const UPLOAD_MESSAGES = {
  done: "Uploaded.",
  empty: "That file is empty.",
  "too-big": "That file is too big. The limit is 20 MB.",
  "wrong-type": "Only PDF, PNG, JPEG and TIFF files can be uploaded.",
  duplicate: "This file is already in the workspace.",
  "no-file": "Choose a file first.",
  queued: "It will be processed again in a moment.",
} as const;

export type UploadCode = keyof typeof UPLOAD_MESSAGES;

/** The code for what the API answered to an upload. */
export function uploadCode(status: number): UploadCode | `failed-${number}` {
  switch (status) {
    case 201:
      return "done";
    case 202:
      return "queued";
    case 400:
      return "empty";
    case 409:
      return "duplicate";
    case 413:
      return "too-big";
    case 415:
      return "wrong-type";
    default:
      return `failed-${status}`; // 0 means the API didn't answer
  }
}

/** The message for a code from the address. Unknown codes get no message. */
export function uploadMessage(code: string | undefined): string | undefined {
  if (!code) {
    return undefined;
  }
  // Object.hasOwn, not "in": "toString" is "in" every object, through JavaScript's built-ins.
  if (Object.hasOwn(UPLOAD_MESSAGES, code)) {
    return UPLOAD_MESSAGES[code as UploadCode];
  }
  const failed = /^failed-(\d{1,3})$/.exec(code);
  return failed ? describeProblem(Number(failed[1])) : undefined;
}

/** 1234567 -> "1.2 MB". */
export function formatSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** How each status is shown, and whether the worker still has to finish with it. */
export const STATUS_LABELS: Record<DocumentInfo["status"], string> = {
  uploaded: "Waiting",
  processing: "Processing…",
  ready: "Ready",
  failed: "Failed",
};

/** True while the worker hasn't finished: the page then checks again by itself. */
export function isPending(status: DocumentInfo["status"]): boolean {
  return status === "uploaded" || status === "processing";
}
