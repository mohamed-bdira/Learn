/**
 * Seal and open cookie values: encrypt them so the browser can store them but
 * can neither read nor change them.
 *
 * Uses JWE (an encrypted JWT) from the jose library, with a key made from
 * AUTH_SECRET. A cookie that was changed, sealed with another secret, or is past
 * its expiry time opens as null.
 */
import { createHash } from "node:crypto";

import { EncryptJWT, jwtDecrypt, type JWTPayload } from "jose";

function keyFrom(secret: string): Uint8Array {
  // AES-256 needs exactly 32 bytes; a SHA-256 hash of the secret is 32 bytes.
  return new Uint8Array(createHash("sha256").update(secret).digest());
}

/** Encrypt `value`, valid until `expiresAt` (seconds since 1970). */
export async function seal(
  value: Record<string, unknown>,
  secret: string,
  expiresAt: number,
): Promise<string> {
  return new EncryptJWT(value as JWTPayload)
    .setProtectedHeader({ alg: "dir", enc: "A256GCM" })
    .setIssuedAt()
    .setExpirationTime(expiresAt)
    .encrypt(keyFrom(secret));
}

/** Decrypt a sealed value, or return null if it can't be trusted. */
export async function open<T>(sealed: string, secret: string, now = new Date()): Promise<T | null> {
  try {
    const { payload } = await jwtDecrypt(sealed, keyFrom(secret), { currentDate: now });
    return payload as T;
  } catch {
    return null; // changed, wrong secret, expired, or not a sealed value at all
  }
}

/** Now, in seconds since 1970: the unit tokens use for times. */
export function nowInSeconds(): number {
  return Math.floor(Date.now() / 1000);
}
