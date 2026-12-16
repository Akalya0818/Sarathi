import { describe, expect, it, vi } from "vitest";
import {
  buildEntraAuthorizeUrl,
  clearEntraPkceStorage,
  exchangeEntraAuthCode,
  isEntraTokenExpired,
  type EntraFrontendConfig,
} from "../src/auth/entraPkce";

const TEST_CFG: EntraFrontendConfig = {
  mode: "enterprise",
  tenantId: "tenant-pearl-1",
  clientId: "client-spa-1",
  apiScope: "api://sarathi-rag/Sarathi.Read",
  redirectUri: "http://localhost:5173",
};

describe("Entra PKCE helper", () => {
  it("builds S256 authorize URL and exchanges code with state validation", async () => {
    const { url, codeVerifier } = await buildEntraAuthorizeUrl(TEST_CFG, "state-123");
    expect(url).toContain("code_challenge_method=S256");
    expect(url).toContain("state=state-123");
    expect(codeVerifier.length).toBeGreaterThanOrEqual(43);

    await expect(
      exchangeEntraAuthCode(TEST_CFG, {
        code: "auth-code-1",
        state: "wrong-state",
        expectedState: "state-123",
        codeVerifier,
      })
    ).rejects.toThrow("OAuth state validation failed");

    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ access_token: "ent-access-tok", expires_in: 600 }),
    });
    const session = await exchangeEntraAuthCode(
      TEST_CFG,
      {
        code: "auth-code-1",
        state: "state-123",
        expectedState: "state-123",
        codeVerifier,
      },
      mockFetch as unknown as typeof fetch
    );
    expect(session.accessToken).toBe("ent-access-tok");
    expect(isEntraTokenExpired(session.expiresAtMs, Date.now())).toBe(false);
    expect(isEntraTokenExpired(session.expiresAtMs, session.expiresAtMs + 1000)).toBe(true);

    sessionStorage.setItem("sarathi_pkce_state", "state-123");
    sessionStorage.setItem("sarathi_pkce_verifier", codeVerifier);
    clearEntraPkceStorage();
    expect(sessionStorage.getItem("sarathi_pkce_state")).toBeNull();
    expect(sessionStorage.getItem("sarathi_pkce_verifier")).toBeNull();
  });
});
