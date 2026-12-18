// Sign-in with Google through our Cognito user pool (ADR 0004).
// OAuth authorization code + PKCE, the same flow as scripts/get_token.py.
import { User, UserManager } from 'oidc-client-ts'
import { config } from './config'

const redirectUri = `${window.location.origin}/`

export const userManager = new UserManager({
  authority: `https://cognito-idp.${config.region}.amazonaws.com/${config.userPoolId}`,
  client_id: config.clientId,
  redirect_uri: redirectUri,
  post_logout_redirect_uri: redirectUri,
  response_type: 'code',
  scope: 'openid email profile',
  // Skip Cognito's own page and go straight to Google: it's our only sign-in option.
  extraQueryParams: { identity_provider: 'Google' },
  automaticSilentRenew: true, // uses the refresh token before the 1-hour access token expires
})

export function signIn(): Promise<void> {
  return userManager.signinRedirect()
}

/** Finish sign-in if Google/Cognito just sent us back here with ?code=... */
export async function finishSignInIfNeeded(): Promise<User | null> {
  const params = new URLSearchParams(window.location.search)
  if (params.has('code') && params.has('state')) {
    const user = await userManager.signinRedirectCallback()
    window.history.replaceState({}, document.title, '/') // drop ?code= from the address bar
    return user
  }
  if (params.has('error')) {
    window.history.replaceState({}, document.title, '/')
    throw new Error(params.get('error_description') || params.get('error') || 'Sign-in failed')
  }
  return userManager.getUser()
}

/** Sign out here and at Cognito (Cognito's logout isn't in its discovery document). */
export async function signOut(): Promise<void> {
  await userManager.removeUser()
  const url = new URL(`${config.signInUrl}/logout`)
  url.searchParams.set('client_id', config.clientId)
  url.searchParams.set('logout_uri', redirectUri)
  window.location.assign(url.toString())
}
