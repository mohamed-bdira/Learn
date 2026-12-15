/**
 * Settings, read from environment variables (frontend/.env.local on your machine).
 *
 * "server-only" makes the build fail if a browser component imports this file,
 * so the client secret can never be sent to the browser by mistake.
 */
import "server-only";

function required(name: string): string {
  const value = process.env[name];
  if (!value) {
    throw new Error(`Missing environment variable ${name}: see frontend/.env.example`);
  }
  return value;
}

export type AuthConfig = {
  appUrl: string; // where this frontend runs, e.g. http://localhost:3000
  issuer: string; // the sign-in provider, e.g. https://accounts.google.com
  clientId: string; // our app's id at the provider
  clientSecret: string; // our app's password at the provider: never in the browser
  secret: string; // encrypts our cookies
};

export function authConfig(): AuthConfig {
  const secret = required("AUTH_SECRET");
  if (secret.length < 32) {
    throw new Error("AUTH_SECRET must be at least 32 characters: run `openssl rand -base64 32`");
  }
  return {
    appUrl: required("APP_URL"),
    issuer: required("OIDC_ISSUER"),
    clientId: required("OIDC_CLIENT_ID"),
    clientSecret: required("OIDC_CLIENT_SECRET"),
    secret,
  };
}

/** Where the API runs, e.g. http://localhost:8000. */
export function apiUrl(): string {
  return required("API_URL");
}
