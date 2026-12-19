import Keycloak from 'keycloak-js';
import type { AuthState } from '../types/domain';

const AUTH_ENABLED = (import.meta.env.VITE_AUTH_ENABLED ?? 'false').toLowerCase() === 'true';
const KEYCLOAK_URL = import.meta.env.VITE_KEYCLOAK_URL || 'http://localhost:8080';
const KEYCLOAK_REALM = import.meta.env.VITE_KEYCLOAK_REALM || 'fala-grande-natal';
const KEYCLOAK_CLIENT_ID = import.meta.env.VITE_KEYCLOAK_CLIENT_ID || 'plataforma';

let keycloakInstance: Keycloak | null = null;

function buildInstance(): Keycloak {
  if (!keycloakInstance) {
    keycloakInstance = new Keycloak({
      url: KEYCLOAK_URL,
      realm: KEYCLOAK_REALM,
      clientId: KEYCLOAK_CLIENT_ID,
    });
  }
  return keycloakInstance;
}

export function isAuthEnabled(): boolean {
  return AUTH_ENABLED;
}

export async function initAuth(): Promise<AuthState> {
  if (!AUTH_ENABLED) {
    return {
      enabled: false,
      initialized: true,
      authenticated: true,
      unreachable: false,
      username: 'demo',
      roles: ['user', 'gestor'],
    };
  }

  const kc = buildInstance();
  try {
    const authenticated = await Promise.race([
      kc.init({
        onLoad: 'check-sso',
        pkceMethod: 'S256',
        checkLoginIframe: false,
      }),
      new Promise<never>((_, reject) =>
        setTimeout(() => reject(new Error('Keycloak timeout')), 4000)
      ),
    ]);

    const parsed = kc.tokenParsed as
      | { preferred_username?: string; realm_access?: { roles?: string[] } }
      | undefined;

    return {
      enabled: true,
      initialized: true,
      authenticated: Boolean(authenticated),
      unreachable: false,
      username: authenticated ? parsed?.preferred_username ?? 'usuario' : null,
      roles: authenticated ? parsed?.realm_access?.roles ?? [] : [],
    };
  } catch {
    // Permite navegar em modo leitura mesmo se o Keycloak ainda estiver subindo.
    return {
      enabled: true,
      initialized: true,
      authenticated: false,
      unreachable: true,
      username: null,
      roles: [],
    };
  }
}

export async function getAccessToken(): Promise<string | null> {
  if (!AUTH_ENABLED || !keycloakInstance || !keycloakInstance.authenticated) {
    return null;
  }
  try {
    await keycloakInstance.updateToken(30);
    return keycloakInstance.token ?? null;
  } catch {
    return null;
  }
}

export function login(): void {
  if (!AUTH_ENABLED) return;
  const kc = buildInstance();
  void kc.login({ redirectUri: window.location.href });
}

export function logout(): void {
  if (!AUTH_ENABLED || !keycloakInstance) return;
  void keycloakInstance.logout({ redirectUri: window.location.origin });
}
