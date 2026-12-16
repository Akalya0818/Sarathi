/**
 * Microsoft Entra ID OAuth 2.0 Authorization Code + PKCE helper (public SPA client).
 * Never stores or accepts client secrets in frontend configuration.
 */

export type FrontendAuthMode = "demo" | "enterprise";

export interface EntraFrontendConfig {
  mode: FrontendAuthMode;
  tenantId: string;
  clientId: string;
  apiScope: string;
  redirectUri: string;
}

export function getFrontendAuthConfig(): EntraFrontendConfig {
  const rawMode = (import.meta.env.VITE_AUTH_MODE as string | undefined)?.trim();
  const mode: FrontendAuthMode = rawMode === "enterprise" ? "enterprise" : "demo";
  return {
    mode,
    tenantId: (import.meta.env.VITE_ENTRA_TENANT_ID as string | undefined)?.trim() ?? "",
    clientId: (import.meta.env.VITE_ENTRA_CLIENT_ID as string | undefined)?.trim() ?? "",
    apiScope:
      (import.meta.env.VITE_ENTRA_API_SCOPE as string | undefined)?.trim() ??
      "api://sarathi-rag/Sarathi.Read",
    redirectUri: typeof window !== "undefined" ? window.location.origin : "http://localhost:5173",
  };
}

function base64UrlEncode(bytes: Uint8Array): string {
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function generateCodeVerifier(length = 64): string {
  const bytes = new Uint8Array(length);
  crypto.getRandomValues(bytes);
  return base64UrlEncode(bytes);
}

export async function generateCodeChallenge(verifier: string): Promise<string> {
  const encoded = new TextEncoder().encode(verifier);
  const digest = await crypto.subtle.digest("SHA-256", encoded);
  return base64UrlEncode(new Uint8Array(digest));
}

export interface EntraTokenSession {
  accessToken: string;
  expiresAtMs: number;
}

export async function buildEntraAuthorizeUrl(
  cfg: EntraFrontendConfig,
  state: string
): Promise<{ url: string; codeVerifier: string }> {
  if (!cfg.tenantId || !cfg.clientId) {
    throw new Error(
      "Enterprise Microsoft Entra sign-in is not configured (missing tenant or client ID)."
    );
  }
  const codeVerifier = generateCodeVerifier();
  const codeChallenge = await generateCodeChallenge(codeVerifier);
  const params = new URLSearchParams({
    client_id: cfg.clientId,
    response_type: "code",
    redirect_uri: cfg.redirectUri,
    response_mode: "query",
    scope: `openid profile ${cfg.apiScope}`,
    state,
    code_challenge: codeChallenge,
    code_challenge_method: "S256",
  });
  return {
    url: `https://login.microsoftonline.com/${encodeURIComponent(cfg.tenantId)}/oauth2/v2.0/authorize?${params.toString()}`,
    codeVerifier,
  };
}

export async function exchangeEntraAuthCode(
  cfg: EntraFrontendConfig,
  params: {
    code: string;
    state: string;
    expectedState: string;
    codeVerifier: string;
  },
  fetchFn: typeof fetch = fetch
): Promise<EntraTokenSession> {
  if (!params.state || !params.expectedState || params.state !== params.expectedState) {
    throw new Error("OAuth state validation failed.");
  }
  if (!params.code || !params.codeVerifier) {
    throw new Error("Missing authorization code or PKCE verifier.");
  }
  const tokenUrl = `https://login.microsoftonline.com/${encodeURIComponent(cfg.tenantId)}/oauth2/v2.0/token`;
  const body = new URLSearchParams({
    client_id: cfg.clientId,
    grant_type: "authorization_code",
    code: params.code,
    redirect_uri: cfg.redirectUri,
    code_verifier: params.codeVerifier,
    scope: `openid profile ${cfg.apiScope}`,
  });
  const resp = await fetchFn(tokenUrl, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: body.toString(),
  });
  if (!resp.ok) {
    throw new Error(`Entra token exchange failed (${resp.status}).`);
  }
  const payload = (await resp.json()) as {
    access_token?: string;
    expires_in?: number;
  };
  if (!payload.access_token) {
    throw new Error("Entra token response missing access_token.");
  }
  const expiresInSec = typeof payload.expires_in === "number" ? payload.expires_in : 3600;
  return {
    accessToken: payload.access_token,
    expiresAtMs: Date.now() + expiresInSec * 1000,
  };
}

export function isEntraTokenExpired(expiresAtMs: number | null, nowMs = Date.now()): boolean {
  if (expiresAtMs === null) return false;
  return nowMs >= expiresAtMs - 30_000;
}

export function clearEntraPkceStorage(): void {
  if (typeof sessionStorage !== "undefined") {
    sessionStorage.removeItem("sarathi_pkce_verifier");
    sessionStorage.removeItem("sarathi_pkce_state");
  }
}
