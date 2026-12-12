"""Free public ATS connectors with exact-host SSRF allowlists."""

import ipaddress
from urllib.parse import quote, urlsplit

import httpx

ALLOWED_HOSTS = frozenset({"boards-api.greenhouse.io", "api.lever.co", "api.eu.lever.co"})


class SSRFError(ValueError):
    """Raised when an outbound URL is outside the provider allowlist."""


def validate_public_url(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme != "https":
        raise SSRFError("Only HTTPS provider URLs are allowed")
    if parsed.port is not None:
        raise SSRFError("Provider URLs must not specify a port")
    if parsed.hostname not in ALLOWED_HOSTS:
        raise SSRFError("Host is not in the ATS allowlist")
    try:
        ipaddress.ip_address(parsed.hostname)
    except ValueError:
        pass
    else:
        raise SSRFError("IP literal hosts are not allowed")
    return url


async def fetch_greenhouse(token: str, client: httpx.AsyncClient) -> list[dict[str, object]]:
    clean = quote(token.strip(), safe="")
    url = validate_public_url(
        f"https://boards-api.greenhouse.io/v1/boards/{clean}/jobs?content=true"
    )
    response = await client.get(url, follow_redirects=False)
    response.raise_for_status()
    payload = response.json()
    jobs = payload.get("jobs") if isinstance(payload, dict) else None
    return [job for job in jobs if isinstance(job, dict)] if isinstance(jobs, list) else []


async def fetch_lever(token: str, client: httpx.AsyncClient) -> list[dict[str, object]]:
    clean = quote(token.strip(), safe="")
    region = "eu" if token.strip().lower().startswith("eu.") else None
    host = "api.eu.lever.co" if region else "api.lever.co"
    site = clean[3:] if region else clean
    url = validate_public_url(f"https://{host}/v0/postings/{site}?mode=json&limit=100")
    response = await client.get(url, headers={"Accept": "application/json"}, follow_redirects=False)
    response.raise_for_status()
    payload = response.json()
    return [job for job in payload if isinstance(job, dict)] if isinstance(payload, list) else []
