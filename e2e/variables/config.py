"""Suite-wide variables. Override with `robot --variable NAME:value` (run.ps1 / run.sh do for the ports)."""
import os

BASE_URL = os.environ.get("E2E_BASE_URL", "http://127.0.0.1:8765")
MOCK_URL = os.environ.get("E2E_MOCK_URL", "http://127.0.0.1:4010")
HEADLESS = os.environ.get("E2E_HEADLESS", "True")

# An iPhone-like device: the app is a mobile-first PWA.
VIEWPORT = {"width": 390, "height": 844}
USER_AGENT = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
)
LOCALE = "uk-UA"
TIMEZONE = "Europe/Kyiv"

PASSWORD = "password123"
# Not a real key: the mock AI accepts everything except keys containing "invalid".
VALID_KEY = "fake-placeholder-key-0000"
INVALID_KEY = "fake-invalid-placeholder-key"
