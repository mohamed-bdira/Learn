/**
 * Talking to the sign-in provider with OpenID Connect, through openid-client,
 * a certified OpenID Connect library.
 */
import "server-only";

import * as client from "openid-client";

import { authConfig } from "@/lib/config";

let discovered: Promise<client.Configuration> | undefined;

/**
 * The provider's settings, read once from its discovery document
 * (<issuer>/.well-known/openid-configuration): where to send people to sign
 * in, where to exchange codes for tokens, where its public keys are.
 */
export function oidcClient(): Promise<client.Configuration> {
  if (!discovered) {
    const { issuer, clientId, clientSecret } = authConfig();
    discovered = client.discovery(new URL(issuer), clientId, clientSecret).catch((error) => {
      discovered = undefined; // try again on the next request
      throw error;
    });
  }
  return discovered;
}

/** Where the provider sends people back to. Must be registered at the provider. */
export function redirectUri(): string {
  return new URL("/auth/callback", authConfig().appUrl).toString();
}
