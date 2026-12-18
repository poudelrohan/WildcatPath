"""Sign in with Google from the terminal and get a token for the chat API (testing).

Opens the Cognito sign-in page in your browser; after you pick your Google
account, Cognito sends a one-time code back to this script on localhost:8765,
and the script swaps it for tokens (OAuth "authorization code" with PKCE, the
same flow the Phase 7 website will use).

The access token is saved to .token (ignored by git, readable only by you) and
lasts 1 hour. Then:
    curl -X POST "$CHAT_URL" -H "Authorization: Bearer $(cat .token)" \
         -H "Content-Type: application/json" -d '{"question": "How much is tuition?"}'

Run from the repo root:
    AWS_PROFILE=wildcatpath-dev python scripts/get_token.py
"""

import base64
import hashlib
import http.server
import json
import os
import secrets
import sys
import time
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

import boto3

REPO_ROOT = Path(__file__).resolve().parents[1]
TOKEN_FILE = REPO_ROOT / ".token"
REDIRECT_URI = "http://localhost:8765/callback"  # listed in infra/infra/auth_stack.py


def stack_outputs(name: str) -> dict:
    stack = boto3.client("cloudformation").describe_stacks(StackName=name)["Stacks"][0]
    return {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}


def wait_for_code(expected_state: str) -> str:
    """Serve one request on localhost:8765 and return the ?code= Cognito sends back."""
    received = {}

    class Callback(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            if url.path != "/callback":  # e.g. the browser asking for /favicon.ico
                self.send_response(404)
                self.end_headers()
                return
            query = urllib.parse.parse_qs(url.query)
            received.update({k: v[0] for k, v in query.items()})
            ok = "code" in received and received.get("state") == expected_state
            self.send_response(200 if ok else 400)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"Signed in. You can close this tab." if ok else b"Sign-in failed. See the terminal.")

        def log_message(self, *args):
            pass  # keep the terminal quiet

    # Keep answering requests (the browser may ask for /favicon.ico first) until
    # Cognito's reply arrives on /callback, or 5 minutes pass.
    deadline = time.monotonic() + 300
    with http.server.HTTPServer(("127.0.0.1", 8765), Callback) as server:
        server.timeout = 5
        while "code" not in received and "error" not in received:
            if time.monotonic() > deadline:
                sys.exit("Sign-in timed out after 5 minutes. Run the script again.")
            server.handle_request()
    if received.get("state") != expected_state:
        sys.exit("Sign-in failed: the reply didn't match this request.")
    if "code" not in received:
        sys.exit(f"Sign-in failed: {received.get('error_description') or received.get('error')}")
    return received["code"]


def main() -> None:
    auth = stack_outputs("WildcatPath-Auth")
    sign_in_url, client_id = auth["SignInUrl"], auth["UserPoolClientId"]

    # PKCE: a random secret only this script knows, so a stolen code is useless.
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)

    authorize = f"{sign_in_url}/oauth2/authorize?" + urllib.parse.urlencode({
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": REDIRECT_URI,
        "scope": "openid email profile",
        "identity_provider": "Google",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })
    print("Opening the sign-in page in your browser...")
    webbrowser.open(authorize)
    code = wait_for_code(state)

    request = urllib.request.Request(
        f"{sign_in_url}/oauth2/token",
        data=urllib.parse.urlencode({
            "grant_type": "authorization_code",
            "client_id": client_id,
            "code": code,
            "redirect_uri": REDIRECT_URI,
            "code_verifier": verifier,
        }).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        tokens = json.load(response)

    TOKEN_FILE.write_text(tokens["access_token"])
    os.chmod(TOKEN_FILE, 0o600)
    chat_url = stack_outputs("WildcatPath-Api").get("ChatUrl", "<ChatUrl output of WildcatPath-Api>")
    print(f"Saved your access token to .token (valid {tokens.get('expires_in', 3600) // 60} minutes).")
    print(f"Chat URL: {chat_url}")


if __name__ == "__main__":
    main()
