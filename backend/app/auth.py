"""Sign in with Google.

The website shows Google's sign-in button; Google gives it an ID token; we check that token with Google
and then give the browser our own session token (we store only a hash of it).
Set GOOGLE_CLIENT_ID in backend/.env and VITE_GOOGLE_CLIENT_ID for the website (the same value).
"""
import os

import httpx

TOKENINFO = "https://oauth2.googleapis.com/tokeninfo"


def enabled() -> bool:
    return bool(os.getenv("GOOGLE_CLIENT_ID", "").strip())


class AuthError(Exception):
    pass


async def verify_google(credential: str) -> dict:
    """Returns {sub, email, name, picture} for a valid Google ID token made for our app."""
    if not enabled():
        raise AuthError("Google sign-in isn't set up. Add GOOGLE_CLIENT_ID to the backend settings.")
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(TOKENINFO, params={"id_token": credential})
    if r.status_code != 200:
        raise AuthError("Google didn't accept that sign-in. Try again.")
    info = r.json()
    if info.get("aud") != os.getenv("GOOGLE_CLIENT_ID", "").strip():
        raise AuthError("That sign-in was made for a different app.")
    if info.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise AuthError("That sign-in didn't come from Google.")
    if str(info.get("email_verified")).lower() != "true":
        raise AuthError("Your Google email isn't verified yet.")
    return {"sub": info["sub"], "email": info["email"].lower(), "name": info.get("name", ""), "picture": info.get("picture", "")}
