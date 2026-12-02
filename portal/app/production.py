"""Production-only startup checks. Never log secret values."""
import os
from pathlib import Path
from urllib.parse import urlparse


def base_url() -> str:
    configured = os.getenv('APP_BASE_URL', '').strip().rstrip('/')
    if configured:
        return configured
    domain = os.getenv('RAILWAY_PUBLIC_DOMAIN', '').strip()
    if domain:
        return 'https://' + domain
    return ''
