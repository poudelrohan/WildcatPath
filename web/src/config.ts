// Where the site finds sign-in and the chat API. None of these are secrets: they
// all end up in the page anyway. Values come from VITE_* variables at build time:
// web/.env.local on your laptop (ignored by git), `aws amplifygen3 var set` on Amplify.

function required(name: string): string {
  const value = import.meta.env[name] as string | undefined
  if (!value) throw new Error(`Missing ${name}: see web/README.md`)
  return value.replace(/\/$/, '')
}

const base = {
  region: 'us-east-1',
  userPoolId: required('VITE_USER_POOL_ID'), // WildcatPath-Auth output UserPoolId
  clientId: required('VITE_USER_POOL_CLIENT_ID'), // WildcatPath-Auth output UserPoolClientId
  signInUrl: required('VITE_SIGN_IN_URL'), // WildcatPath-Auth output SignInUrl
  chatUrl: required('VITE_CHAT_URL'), // WildcatPath-Api output ChatUrl
}

// Every route lives next to /chat: https://<api>/chat -> https://<api>
const apiUrl = base.chatUrl.replace(/\/chat$/, '')


export const config = { ...base, apiUrl }
