#!/usr/bin/env python3
"""Ambil daftar artikel terbaru dari link author di config.json (NU Online & RSS/Atom)."""

from __future__ import annotations

import datetime as dt
import email.utils
import html
import json
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT_DIR / "config.json"
OUTPUT_PATH = ROOT_DIR / "articles.json"

DEFAULT_AUTHOR_LINKS = [
    {"url": "https://jatim.nu.or.id/author/a-habiburrahman", "label": ""},
    {"url": "https://nu.or.id/author/a-habiburrahman", "label": ""},
]

USER_AGENT = "Mozilla/5.0 (compatible; HabiburrahmanBioBot/1.0)"
TIMEOUT_SECONDS = 20

LIST_MARKER = "flex-1 bg-white dark:bg-black-dark flex-1 mt-9"
CARD_MARKER = '<div class="border-gray2 flex w-full border-b-2 border-dashed'

MONTH_MAP = {
    "januari": 1,
    "februari": 2,
    "maret": 3,
    "april": 4,
    "mei": 5,
    "juni": 6,
    "juli": 7,
    "agustus": 8,
    "september": 9,
    "oktober": 10,
    "november": 11,
    "desember": 12,
}

SHORT_MONTHS = {
    1: "Jan",
    2: "Feb",
    3: "Mar",
    4: "Apr",
    5: "Mei",
    6: "Jun",
    7: "Jul",
    8: "Agu",
    9: "Sep",
    10: "Okt",
    11: "Nov",
    12: "Des",
}

WIB = dt.timezone(dt.timedelta(hours=7))


def clean_text(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def format_short_date(parsed: dt.datetime) -> str:
    return f"{parsed.day} {SHORT_MONTHS[parsed.month]} {parsed.year}"


def parse_indonesian_date(date_text: str) -> tuple[str, str]:
    """Konversi teks tanggal NU Online ke (publishedAt ISO-8601, shortDate)."""
    if not date_text:
        return "", ""

    match = re.search(
        r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})(?:\s*\|\s*(\d{1,2}):(\d{2}))?",
        date_text,
    )
    if not match:
        return "", date_text.strip()

    day = int(match.group(1))
    month_name = match.group(2).lower()
    year = int(match.group(3))
    hour = int(match.group(4)) if match.group(4) else 0
    minute = int(match.group(5)) if match.group(5) else 0

    month = MONTH_MAP.get(month_name)
    if not month:
        return "", date_text.strip()

    try:
        parsed = dt.datetime(year, month, day, hour, minute, 0, tzinfo=WIB)
    except ValueError:
        return "", date_text.strip()

    return parsed.isoformat(), format_short_date(parsed)


def parse_feed_date(raw_date: str) -> tuple[str, str, str]:
    """Konversi tanggal RSS/Atom ke (publishedAt ISO-8601, shortDate, dateText)."""
    raw = (raw_date or "").strip()
    if not raw:
        return "", "", ""

    parsed: dt.datetime | None = None

    try:
        parsed = email.utils.parsedate_to_datetime(raw)
    except (TypeError, ValueError, IndexError):
        parsed = None

    if parsed is None:
        iso_candidate = raw.replace("Z", "+00:00")
        try:
            parsed = dt.datetime.fromisoformat(iso_candidate)
        except ValueError:
            parsed = None

    if parsed is None:
        return "", raw, raw

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=WIB)
    else:
        parsed = parsed.astimezone(WIB)

    short_date = format_short_date(parsed)
    return parsed.isoformat(), short_date, short_date


def fetch_url(url: str) -> tuple[str, str]:
    """Ambil isi URL dan kembalikan (body_text, content_type)."""
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": (
                "text/html,application/xhtml+xml,application/xml,"
                "application/rss+xml,application/atom+xml;q=0.9,*/*;q=0.8"
            ),
            "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
        },
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        content_type = response.headers.get("Content-Type", "")
        charset = response.headers.get_content_charset() or "utf-8"
        body = response.read().decode(charset, errors="replace")
        return body, content_type


def is_nu_online_url(url: str) -> bool:
    host = urllib.parse.urlparse(url).netloc.lower()
    return host == "nu.or.id" or host.endswith(".nu.or.id")


def infer_portal_name(
    source_url: str,
    explicit_label: str = "",
    feed_title: str = "",
    page_html: str = "",
) -> str:
    if explicit_label.strip():
        return explicit_label.strip()

    host = urllib.parse.urlparse(source_url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]

    if host == "nu.or.id":
        return "NU Online"
    if host.endswith(".nu.or.id"):
        subdomain = host.split(".")[0].replace("-", " ").title()
        return f"NU Online {subdomain}"

    if feed_title.strip():
        return clean_text(feed_title)

    if page_html:
        meta_match = re.search(
            r'<meta\s+[^>]*property=["\']og:site_name["\'][^>]*content=["\']([^"\']+)["\']',
            page_html,
            re.IGNORECASE,
        )
        if not meta_match:
            meta_match = re.search(
                r'<meta\s+[^>]*content=["\']([^"\']+)["\'][^>]*property=["\']og:site_name["\']',
                page_html,
                re.IGNORECASE,
            )
        if meta_match:
            site_name = clean_text(meta_match.group(1))
            if site_name:
                return site_name

    return host or "Artikel"


def parse_nu_online_articles(page_html: str, portal: str, source_url: str) -> list[dict[str, str]]:
    start = page_html.find(LIST_MARKER)
    if start == -1:
        raise ValueError(f"Marker daftar artikel tidak ditemukan di {source_url}")

    chunk = page_html[start:]
    sidebar_pos = chunk.find("Terpopuler")
    if sidebar_pos != -1:
        chunk = chunk[:sidebar_pos]

    raw_cards = chunk.split(CARD_MARKER)[1:]
    articles: list[dict[str, str]] = []

    for card in raw_cards:
        # Cari blok <a href="..."> yang langsung membungkus <h2 ...>judul</h2>
        # Gunakan (?:(?!</a>).)*? agar tidak melompat dari tag <a> kategori ke artikel.
        anchor_match = None
        for candidate in re.finditer(
            r'<a\s+[^>]*href="([^"]+)"[^>]*>((?:(?!</a>).)*)</a>',
            card,
            re.DOTALL | re.IGNORECASE,
        ):
            if re.search(r"<h2[^>]*>.*?</h2>", candidate.group(2), re.DOTALL | re.IGNORECASE):
                anchor_match = candidate
                break
        if not anchor_match:
            continue

        href = html.unescape(anchor_match.group(1)).strip()
        anchor_inner = anchor_match.group(2)
        h2_match = re.search(r"<h2[^>]*>(.*?)</h2>", anchor_inner, re.DOTALL | re.IGNORECASE)
        title = clean_text(h2_match.group(1)) if h2_match else ""
        if not href or not title:
            continue

        url = urllib.parse.urljoin(source_url, href)

        cat_match = re.search(
            r'<a\s+[^>]*class="[^"]*bg-green-500[^"]*"[^>]*>(.*?)</a>',
            card,
            re.DOTALL | re.IGNORECASE,
        )
        category = clean_text(cat_match.group(1)) if cat_match else "Artikel"

        date_match = re.search(r"<p[^>]*>(.*?)</p>", anchor_inner, re.DOTALL | re.IGNORECASE)
        date_text = clean_text(date_match.group(1)) if date_match else ""
        published_at, short_date = parse_indonesian_date(date_text)

        img_match = re.search(r'<img\s+[^>]*src="([^"]+)"', card, re.IGNORECASE)
        image = ""
        if img_match:
            image = urllib.parse.urljoin(source_url, html.unescape(img_match.group(1)).strip())

        articles.append(
            {
                "title": title,
                "url": url,
                "image": image,
                "category": category or "Artikel",
                "portal": portal,
                "dateText": date_text,
                "shortDate": short_date,
                "publishedAt": published_at,
            }
        )

    return articles


def local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1].lower() if "}" in tag else tag.lower()


def extract_image_from_feed_item(item: ET.Element, base_url: str, fallback_html: str) -> str:
    for elem in item.iter():
        name = local_tag(elem.tag)
        if name in ("content", "thumbnail"):
            media_url = elem.attrib.get("url", "").strip()
            media_type = elem.attrib.get("type", "").lower()
            medium = elem.attrib.get("medium", "").lower()
            if media_url and (
                name == "thumbnail" or medium == "image" or media_type.startswith("image/") or not media_type
            ):
                return urllib.parse.urljoin(base_url, media_url)
        elif name == "enclosure":
            enc_url = elem.attrib.get("url", "").strip()
            enc_type = elem.attrib.get("type", "").lower()
            if enc_url and enc_type.startswith("image/"):
                return urllib.parse.urljoin(base_url, enc_url)

    if fallback_html:
        img_match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', fallback_html, re.IGNORECASE)
        if img_match:
            return urllib.parse.urljoin(base_url, html.unescape(img_match.group(1)).strip())

    return ""


def parse_rss_or_atom(
    xml_text: str,
    feed_url: str,
    source_url: str,
    explicit_label: str = "",
    page_html: str = "",
) -> tuple[str, list[dict[str, str]]]:
    root = ET.fromstring(xml_text.strip())
    root_name = local_tag(root.tag)

    feed_title = ""
    raw_items: list[ET.Element] = []

    if root_name == "feed":
        # Atom feed
        for child in root:
            name = local_tag(child.tag)
            if name == "title" and child.text and not feed_title:
                feed_title = child.text.strip()
            elif name == "entry":
                raw_items.append(child)
    else:
        # RSS 2.0 / RDF
        channel = None
        for child in root:
            if local_tag(child.tag) == "channel":
                channel = child
                break
        if channel is not None:
            for child in channel:
                name = local_tag(child.tag)
                if name == "title" and child.text and not feed_title:
                    feed_title = child.text.strip()
                elif name == "item":
                    raw_items.append(child)
        else:
            for elem in root.iter():
                if local_tag(elem.tag) == "item":
                    raw_items.append(elem)

    portal = infer_portal_name(source_url, explicit_label, feed_title, page_html)
    articles: list[dict[str, str]] = []

    for item in raw_items:
        title = ""
        link = ""
        category = ""
        date_raw = ""
        body_html = ""

        for child in item:
            name = local_tag(child.tag)
            text = (child.text or "").strip()

            if name == "title" and not title:
                title = clean_text(text)
            elif name == "link" and not link:
                href_attr = child.attrib.get("href", "").strip()
                rel_attr = child.attrib.get("rel", "alternate").lower()
                if href_attr and rel_attr in ("alternate", ""):
                    link = href_attr
                elif text:
                    link = text
            elif name == "category" and not category:
                category = clean_text(text or child.attrib.get("term", ""))
            elif name in ("pubdate", "published", "updated", "date") and not date_raw:
                date_raw = text
            elif name in ("encoded", "content", "description", "summary") and text:
                if len(text) > len(body_html):
                    body_html = text

        if not title or not link:
            continue

        resolved_url = urllib.parse.urljoin(feed_url, html.unescape(link))
        published_at, short_date, date_text = parse_feed_date(date_raw)
        image = extract_image_from_feed_item(item, resolved_url, body_html)

        articles.append(
            {
                "title": title,
                "url": resolved_url,
                "image": image,
                "category": category or "Artikel",
                "portal": portal,
                "dateText": date_text,
                "shortDate": short_date,
                "publishedAt": published_at,
            }
        )

    return portal, articles


def discover_feed_url(page_html: str, base_url: str) -> str:
    pattern = re.compile(r"<link\s+[^>]*>", re.IGNORECASE)
    for tag in pattern.findall(page_html):
        if re.search(r'rel=["\'][^"\']*alternate[^"\']*["\']', tag, re.IGNORECASE) and re.search(
            r'type=["\']application/(rss|atom)\+xml["\']', tag, re.IGNORECASE
        ):
            href_match = re.search(r'href=["\']([^"\']+)["\']', tag, re.IGNORECASE)
            if href_match:
                return urllib.parse.urljoin(base_url, html.unescape(href_match.group(1)).strip())
    return ""


def fetch_source_articles(source_url: str, explicit_label: str = "") -> tuple[str, list[dict[str, str]]]:
    body, content_type = fetch_url(source_url)
    lower_ct = content_type.lower()
    trimmed = body.lstrip()

    # 1. Jika situs jaringan NU Online (atau punya marker kartu NU Online)
    if is_nu_online_url(source_url) or LIST_MARKER in body:
        portal = infer_portal_name(source_url, explicit_label, page_html=body)
        items = parse_nu_online_articles(body, portal, source_url)
        return portal, items

    # 2. Jika URL langsung berupa RSS/Atom XML
    if (
        "xml" in lower_ct
        or trimmed.startswith("<?xml")
        or trimmed.startswith("<rss")
        or trimmed.startswith("<feed")
    ):
        return parse_rss_or_atom(body, source_url, source_url, explicit_label)

    # 3. Auto-deteksi RSS/Atom feed dari tag <link rel="alternate"> di HTML
    feed_url = discover_feed_url(body, source_url)
    if not feed_url:
        raise ValueError(
            f"Tidak ditemukan RSS/Atom feed pada {source_url}. "
            "Coba gunakan link feed RSS langsung atau portal jaringan NU Online."
        )

    feed_xml, _ = fetch_url(feed_url)
    return parse_rss_or_atom(feed_xml, feed_url, source_url, explicit_label, page_html=body)


def load_author_sources() -> list[dict[str, str]]:
    if CONFIG_PATH.exists():
        try:
            config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            raw_links = config.get("authorLinks") if isinstance(config, dict) else None
            if isinstance(raw_links, list):
                parsed: list[dict[str, str]] = []
                for entry in raw_links:
                    if isinstance(entry, str) and entry.strip():
                        parsed.append({"url": entry.strip(), "label": ""})
                    elif isinstance(entry, dict) and str(entry.get("url", "")).strip():
                        parsed.append(
                            {
                                "url": str(entry.get("url", "")).strip(),
                                "label": str(entry.get("label", "")).strip(),
                            }
                        )
                if parsed:
                    return parsed
        except (OSError, json.JSONDecodeError) as exc:
            print(f"[WARN] Gagal membaca config.json ({exc}), memakai sumber default.", file=sys.stderr)

    return DEFAULT_AUTHOR_LINKS


def load_existing_data() -> dict | None:
    if not OUTPUT_PATH.exists():
        return None
    try:
        return json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def main() -> int:
    sources = load_author_sources()
    existing = load_existing_data()
    existing_articles: list[dict] = existing.get("articles", []) if isinstance(existing, dict) else []

    combined: list[dict[str, str]] = []
    success_count = 0

    for source in sources:
        source_url = source["url"]
        explicit_label = source.get("label", "")
        fallback_portal = infer_portal_name(source_url, explicit_label)

        try:
            portal, items = fetch_source_articles(source_url, explicit_label)
            if not items:
                raise ValueError(f"Tidak ada artikel yang berhasil di-parse dari {source_url}")
            print(f"[OK] {portal} ({source_url}): {len(items)} artikel diambil.")
            combined.extend(items)
            success_count += 1
        except (urllib.error.URLError, TimeoutError, ValueError, OSError, ET.ParseError) as exc:
            print(f"[WARN] Gagal mengambil {source_url}: {exc}", file=sys.stderr)
            fallback_items = [a for a in existing_articles if a.get("portal") == fallback_portal]
            if fallback_items:
                print(
                    f"[INFO] Mempertahankan {len(fallback_items)} artikel lama dari {fallback_portal}.",
                    file=sys.stderr,
                )
                combined.extend(fallback_items)

    if success_count == 0:
        print("[ERROR] Semua sumber gagal diambil. articles.json tidak diubah.", file=sys.stderr)
        return 1

    # Deduplikasi berdasarkan URL sambil mempertahankan data pertama (terbaru)
    deduped: dict[str, dict[str, str]] = {}
    for item in combined:
        url = item.get("url", "").strip()
        if not url:
            continue
        if url not in deduped:
            deduped[url] = item

    sorted_articles = sorted(
        deduped.values(),
        key=lambda x: (x.get("publishedAt") or "", x.get("title") or ""),
        reverse=True,
    )

    if existing is not None and sorted_articles == existing_articles:
        print("Tidak ada perubahan artikel.")
        return 0

    payload = {
        "updatedAt": dt.datetime.now(WIB).replace(microsecond=0).isoformat(),
        "total": len(sorted_articles),
        "sources": [s["url"] for s in sources],
        "articles": sorted_articles,
    }

    OUTPUT_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[DONE] Menulis {len(sorted_articles)} artikel ke {OUTPUT_PATH.name}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
