# WildcatPath website

React + Vite chat site. Google sign-in through the Cognito user pool, answers from the chat API, saved chats and a "What WildcatPath remembers" page.

To check screens without AWS: run `npm run dev`, then in the browser console `sessionStorage.setItem('wildcatpath:mock', '1')` and reload. That turns on a fake sign-in and API (`src/dev/mockApi.ts`), dev builds only.

## Settings

The site needs four values at build time. None are secrets: they end up in the page anyway.

| Variable | Where it comes from |
|---|---|
| `VITE_USER_POOL_ID` | `WildcatPath-Auth` stack output `UserPoolId` |
| `VITE_USER_POOL_CLIENT_ID` | `WildcatPath-Auth` stack output `UserPoolClientId` |
| `VITE_SIGN_IN_URL` | `WildcatPath-Auth` stack output `SignInUrl` |
| `VITE_CHAT_URL` | `WildcatPath-Api` stack output `ChatUrl` |

- On your laptop: put them in `web/.env.local` (ignored by git).
- On Amplify: `aws amplifygen3 var set <NAME> <value> -e preview -e production`, then redeploy.

The site's address must also be in `SITE_ORIGINS` in `infra/infra/auth_stack.py` (sign-in return address and CORS), then `cdk deploy WildcatPath-Auth WildcatPath-Api`.

## Run and deploy

```bash
npm install
npm run dev          # http://localhost:5173
npm run build && npm run lint
aws amplifygen3 deploy                 # preview: https://preview-udvq--wildcatpath.amplify.app
aws amplifygen3 deploy -e production   # https://wildcatpath.amplify.app
```
