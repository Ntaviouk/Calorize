from app.config import settings


def verify_google_credential(credential: str) -> dict:
    """Verify a Google Identity Services ID token. Returns the claims (sub, email, name, email_verified)."""
    from google.auth.transport import requests as g_requests
    from google.oauth2 import id_token

    return id_token.verify_oauth2_token(credential, g_requests.Request(), settings.google_client_id)
