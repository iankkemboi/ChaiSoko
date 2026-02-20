import logging
import re
from typing import Dict, Optional, List
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "de-DE,de;q=0.9,en;q=0.8",
}

EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
# Broader phone: German (+49, 0049, 0) plus generic international (+XX)
PHONE_PATTERN = re.compile(r"(?:\+49|0049|\+\d{1,3}|0)\s*[\d\s/\-().]{6,20}")

SOCIAL_PLATFORMS = [
    ("instagram", re.compile(r"instagram\.com/(?!p/|reel/|explore/)([^/?\"'\s]+)")),
    ("facebook", re.compile(r"facebook\.com/(?!sharer|share|dialog/)([^/?\"'\s]+)")),
    ("linkedin", re.compile(r"linkedin\.com/(?:company|in)/([^/?\"'\s]+)")),
    ("twitter", re.compile(r"(?:twitter|x)\.com/(?!share|intent/)([^/?\"'\s]+)")),
    ("youtube", re.compile(r"youtube\.com/(?:channel|@|c/)([^/?\"'\s]+)")),
    ("tiktok", re.compile(r"tiktok\.com/@([^/?\"'\s]+)")),
]

IMPRESSUM_TERMS = ["impressum", "kontakt", "contact", "about", "über uns", "datenschutz"]


def extract_emails(text: str, soup: BeautifulSoup) -> set:
    emails = set()
    for mailto in soup.find_all("a", href=re.compile(r"^mailto:", re.I)):
        email = mailto["href"].replace("mailto:", "").split("?")[0].strip().lower()
        if email and "@" in email:
            emails.add(email)
    for match in EMAIL_PATTERN.findall(text):
        m = match.lower()
        if not any(m.endswith(ext) for ext in (".png", ".jpg", ".gif", ".css", ".js", ".svg")):
            if not any(skip in m for skip in ["example.", "sentry.", "wixpress.", "schema."]):
                emails.add(m)
    return emails


def extract_phones(text: str) -> set:
    phones = set()
    for match in PHONE_PATTERN.findall(text):
        cleaned = re.sub(r"[^\d+]", "", match)
        if 8 <= len(cleaned) <= 18:
            phones.add(cleaned)
    return phones


def extract_socials(soup: BeautifulSoup) -> List[Dict]:
    seen = set()
    profiles = []
    all_links = [a.get("href", "") for a in soup.find_all("a", href=True)]
    full_text = " ".join(all_links)
    for platform, pattern in SOCIAL_PLATFORMS:
        for link in all_links:
            m = pattern.search(link)
            if m and link not in seen:
                handle = m.group(1).rstrip("/")
                if handle and len(handle) > 1 and handle not in ("undefined", "null"):
                    seen.add(link)
                    profiles.append({"platform": platform, "url": link})
                    break
    return profiles


async def fetch_html(client: httpx.AsyncClient, url: str, timeout: int = 8) -> Optional[str]:
    """Fetch HTML, trying https then http fallback."""
    try:
        resp = await client.get(url, headers=HEADERS, timeout=timeout, follow_redirects=True)
        resp.raise_for_status()
        return resp.text
    except (httpx.HTTPStatusError, httpx.TimeoutException, httpx.ConnectError):
        # Try http fallback if https failed
        if url.startswith("https://"):
            http_url = "http://" + url[8:]
            try:
                resp = await client.get(http_url, headers=HEADERS, timeout=timeout, follow_redirects=True)
                resp.raise_for_status()
                logger.info(f"[ENRICH] http fallback succeeded for {http_url}")
                return resp.text
            except Exception:
                pass
    except Exception:
        pass
    return None


async def enrich_business(
    website: Optional[str],
    osm_phone: Optional[str] = None,
    osm_email: Optional[str] = None,
) -> Dict:
    """
    Enrich a business using:
    1. OSM data already scraped (phone, email) — instant, no HTTP
    2. Website crawl — main page + impressum
    """
    result: Dict = {
        "contacts": [],
        "social_profiles": [],
        "status": "failed",
    }

    emails: set = set()
    phones: set = set()

    # --- Stage 1: seed from OSM tags (free, instant) ---
    if osm_phone:
        phones.add(osm_phone)
        logger.info(f"[ENRICH] Seeded phone from OSM: {osm_phone}")
    if osm_email:
        emails.add(osm_email.lower())
        logger.info(f"[ENRICH] Seeded email from OSM: {osm_email}")

    social_profiles: List[Dict] = []

    # --- Stage 2: website crawl ---
    if website:
        if not website.startswith("http"):
            website = f"https://{website}"

        logger.info(f"[ENRICH] Fetching website: {website}")
        async with httpx.AsyncClient(verify=False) as client:
            html = await fetch_html(client, website, timeout=8)

            if html:
                soup = BeautifulSoup(html, "html.parser")
                text = soup.get_text(" ", strip=True)

                emails |= extract_emails(text, soup)
                phones |= extract_phones(text)
                social_profiles = extract_socials(soup)

                logger.info(f"[ENRICH] Main page: {len(emails)} emails, {len(phones)} phones, {len(social_profiles)} socials")

                # --- Stage 3: impressum / contact sub-page ---
                impressum_links = []
                for a in soup.find_all("a", href=True):
                    combined = (a.get_text() + " " + a.get("href", "")).lower()
                    if any(t in combined for t in IMPRESSUM_TERMS):
                        href = a.get("href", "")
                        if href and not href.startswith(("mailto:", "tel:", "javascript:")):
                            impressum_links.append(href)

                for imp_href in impressum_links[:2]:
                    try:
                        imp_url = imp_href if imp_href.startswith("http") else urljoin(website, imp_href)
                        imp_html = await fetch_html(client, imp_url, timeout=5)
                        if imp_html:
                            imp_soup = BeautifulSoup(imp_html, "html.parser")
                            imp_text = imp_soup.get_text(" ", strip=True)
                            emails |= extract_emails(imp_text, imp_soup)
                            phones |= extract_phones(imp_text)
                            logger.info(f"[ENRICH] Impressum page added data: {len(emails)} emails, {len(phones)} phones")
                    except Exception as e:
                        logger.debug(f"[ENRICH] Impressum fetch failed: {e}")
            else:
                logger.warning(f"[ENRICH] Could not fetch {website}")
    else:
        logger.info("[ENRICH] No website, using OSM data only")

    # --- Build result ---
    if emails or phones:
        result["contacts"] = [{
            "email": next(iter(emails)) if emails else None,
            "phone": next(iter(phones)) if phones else None,
            "name": None,
            "role": None,
        }]

    result["social_profiles"] = social_profiles

    has_email = bool(emails)
    has_phone = bool(phones)
    has_socials = bool(social_profiles)

    if has_email:
        result["status"] = "success"
    elif has_phone or has_socials:
        result["status"] = "partial"
    else:
        result["status"] = "failed"

    logger.info(
        f"[ENRICH] Done: status={result['status']}, "
        f"email={'yes' if has_email else 'no'}, "
        f"phone={'yes' if has_phone else 'no'}, "
        f"socials={len(social_profiles)}"
    )
    return result
