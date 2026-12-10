// How the person signs in. The assistant says which way this deploy uses: the development picker, or Microsoft
// Entra ID. With Entra the page sends the person to Microsoft, comes back with a token for Lore, keeps it in memory,
// renews it quietly, and hands it to every call as the X-Lore-Token header, exactly where the picker's token goes.
import { PublicClientApplication, type AccountInfo } from "@azure/msal-browser";
import { signInInfo } from "./api";

export type Session = { token: string; name: string; signOut: () => void };
const SCOPE = "access_as_user";   // the one scope Lore's app registration exposes

let msal: PublicClientApplication | null = null;
let scopes: string[] = [];

/** Resolves to the stub mode, or to a signed-in Entra session; may leave the page for Microsoft and never resolve. */
export async function signIn(): Promise<{ mode: "stub" } | { mode: "entra"; session: Session }> {
  const info = await signInInfo();
  if (info.mode !== "entra") return { mode: "stub" };
  scopes = [`api://${info.client_id}/${SCOPE}`];
  msal = new PublicClientApplication({
    auth: { clientId: info.client_id, authority: `https://login.microsoftonline.com/${info.tenant}`,
            redirectUri: window.location.origin + import.meta.env.BASE_URL },
    cache: { cacheLocation: "sessionStorage" },
  });
  await msal.initialize();
  const back = await msal.handleRedirectPromise();
  let account: AccountInfo | null = back?.account ?? msal.getAllAccounts()[0] ?? null;
  if (!account) {
    await msal.loginRedirect({ scopes });
    return new Promise(() => {});   // the page is leaving
  }
  msal.setActiveAccount(account);
  const token = await accessToken(account);
  return { mode: "entra", session: { token, name: account.name || account.username,
                                      signOut: () => { msal?.logoutRedirect({ account }); } } };
}

/** A current token for Lore; MSAL renews it from its cache or quietly from Microsoft. */
export async function renew(): Promise<string | null> {
  const account = msal?.getActiveAccount();
  return msal && account ? accessToken(account) : null;
}

async function accessToken(account: AccountInfo): Promise<string> {
  try {
    return (await msal!.acquireTokenSilent({ scopes, account })).accessToken;
  } catch {
    await msal!.acquireTokenRedirect({ scopes, account });   // the quiet way failed: ask Microsoft again
    return new Promise(() => {});
  }
}
