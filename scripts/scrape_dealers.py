import json
import html as html_lib
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

PODACI_PATH = Path("podaci.json")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36",
    "Accept-Language": "sr-RS,sr;q=0.9,en;q=0.8",
}


def _clean_text(html_str: str) -> str:
    soup = BeautifulSoup(html_str, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup.get_text(" ", strip=True)


def _to_int_rsd(raw: str) -> int | None:
    if not raw:
        return None
    cleaned = re.sub(r"\s+", "", raw).split(",")[0].replace(".", "")
    if cleaned.isdigit():
        return int(cleaned)
    return None


def fetch_tavex_product(url: str, min_val: int, max_val: int) -> tuple[int, int] | None:
    """Parse Tavex 1-4 pcs sell price and Kupujemo (buy) price from exact product page."""
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        if not r.ok:
            print(f"[tavex] HTTP {r.status_code} for {url}")
            return None
        text = _clean_text(r.text)

        sell_v = None
        for pat in (
            r"1\s*[-–]\s*4\s*(?:kom\.?|komada)?\s*[-–:]?\s*([\d.\s]+(?:,\d{2})?)\s*(?:dinara|din|RSD)",
            r"Vrednost proizvoda\s*\(1\s*kom\.?\)\s*[:\-]?\s*([\d.\s]+(?:,\d{2})?)\s*(?:dinara|din|RSD)",
            r"Prodajemo\s*(?:1\+|1\s*kom)?\s*[:\-]?\s*([\d.\s]+(?:,\d{2})?)\s*(?:dinara|din|RSD)",
        ):
            m = re.search(pat, text, re.I)
            if m:
                cand = _to_int_rsd(m.group(1))
                if cand and min_val <= cand <= max_val:
                    sell_v = cand
                    break

        buy_v = None
        for pat in (
            r"Kupujemo\s*[:\-]?\s*([\d.\s]+(?:,\d{2})?)\s*(?:dinara|din|RSD)",
            r"Otkupna cena\s*[:\-]?\s*([\d.\s]+(?:,\d{2})?)\s*(?:dinara|din|RSD)",
        ):
            m = re.search(pat, text, re.I)
            if m:
                cand = _to_int_rsd(m.group(1))
                if cand and min_val <= cand <= max_val:
                    buy_v = cand
                    break

        if sell_v and buy_v and sell_v >= buy_v:
            return sell_v, buy_v
        print(f"[tavex] parse miss {url}: sell={sell_v}, buy={buy_v}")
    except Exception as exc:
        print(f"[tavex] error {url}: {exc}")
    return None


def fetch_zlatni_standard_product(url: str, min_val: int, max_val: int) -> tuple[int, int] | None:
    """Parse Zlatni Standard Spot/Lager sell price and INSTANT otkup buy price."""
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        if not r.ok:
            print(f"[zs] HTTP {r.status_code} for {url}")
            return None
        text = _clean_text(r.text)

        sell_v = None
        for pat in (
            r"Lager\s+cena\s*[:\-]?\s*([\d.\s]+(?:,\d{2})?)\s*(?:dinara|din|RSD)",
            r"Spot\s*/\s*Lager\s*(?:Prodajna\s*)?Cena\s*[:\-]?\s*([\d.\s]+(?:,\d{2})?)\s*(?:dinara|din|RSD)",
            r"Lager\s*osnovica\s*[:\-]?\s*([\d.\s]+(?:,\d{2})?)\s*(?:dinara|din|RSD)",
            r"([\d.]+(?:,\d{2})?)\s*(?:dinara|din|RSD)\s*(?=SMART otkup|Lager|Dodaj u korpu)",
        ):
            m = re.search(pat, text, re.I)
            if m:
                cand = _to_int_rsd(m.group(1))
                if cand and min_val <= cand <= max_val:
                    sell_v = cand
                    break

        buy_v = None
        for pat in (
            r"INSTANT\s*otkup\s*[:\-]?\s*([\d.\s]+(?:,\d{2})?)\s*(?:dinara|din|RSD)",
            r"Otkupna\s*cena\s*[:\-]?\s*([\d.\s]+(?:,\d{2})?)\s*(?:dinara|din|RSD)",
        ):
            m_buy = re.search(pat, text, re.I)
            if m_buy:
                cand = _to_int_rsd(m_buy.group(1))
                if cand and min_val <= cand <= max_val:
                    buy_v = cand
                    break

        if sell_v and buy_v and sell_v >= buy_v:
            return sell_v, buy_v
        print(f"[zs] parse miss {url}: sell={sell_v}, buy={buy_v}")
    except Exception as exc:
        print(f"[zs] error {url}: {exc}")
    return None


def fetch_gaga_all() -> dict[str, tuple[int, int]]:
    """Parse each Gaga product card independently even if title spans multiple tags."""
    out: dict[str, tuple[int, int]] = {}
    try:
        r = requests.get(
            "https://www.menjacnicegaga.rs/sr/investiciono-zlato-i-srebro",
            headers=HEADERS,
            timeout=15,
        )
        if not r.ok:
            print(f"[gaga] HTTP {r.status_code}")
            return out
        soup = BeautifulSoup(r.text, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()

        specs = {
            "ah5": (re.compile(r"Argor\s*[-–]?\s*Heraeus\s*poluga\s*5\s*g\b", re.I), 45000, 140000),
            "ah10": (re.compile(r"Argor\s*[-–]?\s*Heraeus\s*poluga\s*10\s*g\b", re.I), 90000, 260000),
            "ah1oz": (re.compile(r"Argor\s*[-–]?\s*Heraeus\s*poluga\s*1\s*unca\b", re.I), 260000, 750000),
            "phil1oz": (re.compile(r"Bečka\s*Filharmonija\s*srebro\s*1\s*oz\b", re.I), 3500, 25000),
        }

        containers = soup.find_all(["article", "div", "section", "li", "tr"])
        for key, (title_re, lo_b, hi_b) in specs.items():
            best_chunk = None
            best_len = 10**9
            for el in containers:
                txt = el.get_text(" ", strip=True)
                if len(txt) < 20 or len(txt) > 1200:
                    continue
                if title_re.search(txt) and re.search(r"otkupljujemo", txt, re.I):
                    if len(txt) < best_len:
                        best_len = len(txt)
                        best_chunk = txt
            if not best_chunk:
                print(f"[gaga] card miss for {key}")
                continue

            m_title = title_re.search(best_chunk)
            chunk = best_chunk[m_title.start():] if m_title else best_chunk
            m_buy = re.search(r"Otkupljujemo(?:\s*za)?\s*[:\-]?\s*([\d.\s]+(?:,\d{2})?)\s*(?:RSD|din)", chunk, re.I)
            if not m_buy:
                print(f"[gaga] buy miss for {key}")
                continue
            buy_v = _to_int_rsd(m_buy.group(1))
            before_buy = chunk[:m_buy.start()]
            # Prefer prices before any bulk-discount column ("10+ kom", "20+ kom")
            m_bulk = re.search(r"\b\d+\+\s*kom\b", before_buy, re.I)
            sell_zone = before_buy[:m_bulk.start()] if m_bulk else before_buy
            sell_matches = re.findall(r"([\d.\s]+(?:,\d{2})?)\s*(?:RSD|din)", sell_zone, re.I)
            if not sell_matches and m_bulk:
                sell_matches = re.findall(r"([\d.\s]+(?:,\d{2})?)\s*(?:RSD|din)", before_buy, re.I)
            sell_v = None
            for raw_s in sell_matches:
                cand = _to_int_rsd(raw_s)
                if cand and lo_b <= cand <= hi_b:
                    sell_v = cand
                    break
            if sell_v and buy_v and lo_b <= sell_v <= hi_b and lo_b <= buy_v <= hi_b and sell_v >= buy_v:
                out[key] = (sell_v, buy_v)
            else:
                print(f"[gaga] range miss for {key}: sell={sell_v}, buy={buy_v}")
    except Exception as exc:
        print(f"[gaga] error: {exc}")
    return out



def _parse_zlatara_as_html(html_str: str) -> dict[str, tuple[int, int]]:
    """Parse Zlatara AS brzi-cenovnik table rows (strictly avoiding bulk/promo/per-gram prices)."""
    out: dict[str, tuple[int, int]] = {}
    soup = BeautifulSoup(html_str, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    specs = {
        "ah5": (re.compile(r"Zlatna\s+poluga\s+od\s+5\s*g\s+Argor\s*[-–]?\s*Heraeus", re.I), 45000, 140000),
        "ah10": (re.compile(r"Zlatna\s+poluga\s+od\s+10\s*g\s+Argor\s*[-–]?\s*Heraeus", re.I), 90000, 260000),
        "ah1oz": (re.compile(r"(?:Zlatna\s+poluga\s+od\s+31[.,]1\s*g\s+Argor\s*[-–]?\s*Heraeus|Argor\s*[-–]?\s*Heraeus.*?(?:31[.,]1\s*g|1\s*unca|1\s*oz))", re.I), 260000, 750000),
        "phil1oz": (re.compile(r"Srebrna\s+kovanica\s+Bečka\s+Filharmonija\s+1\s*(?:unca|oz)", re.I), 3500, 25000),
    }

    rows = soup.find_all("tr")
    for key, (title_re, lo_b, hi_b) in specs.items():
        matched_row = None
        for tr in rows:
            txt = tr.get_text(" ", strip=True)
            if title_re.search(txt) and re.search(r"RSD", txt, re.I):
                matched_row = txt
                break
        if not matched_row:
            continue
        if "provera cene" in matched_row.lower():
            continue

        # Strictly cut off bulk-discount & promotional columns ("10+ komada", "Popust", "Akcijska cena")
        m_bulk = re.search(r"\b\d+\+\s*kom|\bPopust\s+na\s+količinu|\bPopust\s+\d|\bAkcijsk[ae]\s+cen[ae]|\bSpread\s*:", matched_row, re.I)
        zone = matched_row[:m_bulk.start()] if m_bulk else matched_row

        # Skip per-gram prices ("RSD / g") and promotional/discounted text
        kom_prices = []
        for m in re.finditer(r"([\d.]+(?:,\d{2})?)\s*RSD(?!\s*/\s*g\b)", zone, re.I):
            prefix_ctx = zone[max(0, m.start() - 28):m.start()]
            if re.search(r"po\s+gramu|akcijsk|popust", prefix_ctx, re.I):
                continue
            cand = _to_int_rsd(m.group(1))
            if cand and lo_b <= cand <= hi_b:
                kom_prices.append(cand)

        if len(kom_prices) < 2:
            plain_prices = []
            for m in re.finditer(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+,\d{2})(?![\d.,])", zone):
                prefix_ctx = zone[max(0, m.start() - 28):m.start()]
                if re.search(r"po\s+gramu|akcijsk|popust", prefix_ctx, re.I):
                    continue
                cand = _to_int_rsd(m.group(1))
                if cand and lo_b <= cand <= hi_b and cand not in plain_prices:
                    plain_prices.append(cand)
            if len(plain_prices) >= 2:
                kom_prices = plain_prices

        sell_v = kom_prices[0] if len(kom_prices) >= 1 else None
        buy_v = kom_prices[1] if len(kom_prices) >= 2 else None

        if not buy_v:
            m_buy = re.search(r"Otkupna\s+cena[^\d]{0,30}([\d.]+(?:,\d{2})?)", zone, re.I)
            if m_buy:
                cand_b = _to_int_rsd(m_buy.group(1))
                if cand_b and lo_b <= cand_b <= hi_b:
                    buy_v = cand_b

        if sell_v and buy_v and lo_b <= sell_v <= hi_b and lo_b <= buy_v <= hi_b and sell_v >= buy_v:
            out[key] = (sell_v, buy_v)
    return out


def _fetch_zlatara_as_playwright(url: str) -> dict[str, tuple[int, int]]:
    """Render brzi-cenovnik in headless Chromium until JS replaces 'Provera cene...'."""
    out: dict[str, tuple[int, int]] = {}
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        print(f"[as] playwright unavailable: {exc}")
        return out

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=HEADERS["User-Agent"],
                locale="sr-RS",
            )
            page = context.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=30000)

            for _ in range(15):
                try:
                    txt_now = page.inner_text("body")
                    if "Provera cene" not in txt_now and re.search(r"\d{1,3}(?:\.\d{3})+,\d{2}", txt_now):
                        break
                except Exception:
                    pass
                page.wait_for_timeout(1000)

            out.update(_parse_zlatara_as_html(page.content()))

            def _wait_prices(max_s=10):
                for _ in range(max_s):
                    try:
                        t_body = page.inner_text("body")
                        if "Provera cene" not in t_body:
                            break
                    except Exception:
                        pass
                    page.wait_for_timeout(1000)

            # Handle <select> dropdowns for "Prikaz: Svi proizvodi" and "Proizvođač: Argor Heraeus"
            if len([k for k in ("ah5", "ah10", "ah1oz") if k in out]) < 3:
                try:
                    page.evaluate("""() => {
                        document.querySelectorAll('select').forEach(sel => {
                            const opts = Array.from(sel.options);
                            const allOpt = opts.find(o => /svi\s+proizvodi/i.test(o.text));
                            if (allOpt) {
                                sel.value = allOpt.value;
                                sel.dispatchEvent(new Event('change', { bubbles: true }));
                            }
                            const argOpt = opts.find(o => /argor/i.test(o.text));
                            if (argOpt) {
                                sel.value = argOpt.value;
                                sel.dispatchEvent(new Event('change', { bubbles: true }));
                            }
                        });
                    }""")
                    page.wait_for_timeout(1500)
                    _wait_prices(8)
                    for k, v in _parse_zlatara_as_html(page.content()).items():
                        out.setdefault(k, v)
                except Exception:
                    pass

            # Fallback: click button/tab/label containing "Svi proizvodi" or "Argor Heraeus"
            if len([k for k in ("ah5", "ah10", "ah1oz") if k in out]) < 3:
                for label_pat in (r"Svi\s+proizvodi", r"Argor\s+Heraeus"):
                    try:
                        loc = page.locator("button, a, label, [role='tab'], li, span").filter(has_text=re.compile(label_pat, re.I)).first
                        if loc.count() > 0:
                            loc.click(timeout=3000)
                            page.wait_for_timeout(1500)
                            _wait_prices(8)
                            for k, v in _parse_zlatara_as_html(page.content()).items():
                                out.setdefault(k, v)
                    except Exception:
                        pass

            # Switch to "Investiciono srebro" / "Srebro" tab (skip "ZLATO I SREBRO" header links)
            if "phil1oz" not in out:
                try:
                    # First wait a moment in case phil1oz row is already on the page and still resolving
                    _wait_prices(5)
                    for k, v in _parse_zlatara_as_html(page.content()).items():
                        out.setdefault(k, v)

                    if "phil1oz" not in out:
                        # Prefer returning to brzi-cenovnik if an earlier click navigated away
                        if "brzi-cenovnik" not in page.url:
                            page.goto(url, wait_until="domcontentloaded", timeout=30000)
                            _wait_prices(10)

                        # Try exact tab/button/label matches for silver (never "zlato i srebro")
                        clicked_label = page.evaluate("""() => {
                            const cands = Array.from(document.querySelectorAll('button, [role="tab"], label, li, span, a'));
                            const patterns = [/^srebro$/i, /^investiciono\s+srebro$/i, /^srebrn[ei]\s+kovanic/i];
                            for (const pat of patterns) {
                                for (const el of cands) {
                                    const t = (el.innerText || el.textContent || '').trim();
                                    if (!t || /zlato/i.test(t)) continue;
                                    if (pat.test(t) && el.children.length <= 1) {
                                        const tag = el.tagName.toLowerCase();
                                        const href = el.getAttribute('href') || '';
                                        if (tag === 'a' && href && !href.startsWith('#') && !/brzi-cenovnik/i.test(href)) {
                                            continue;
                                        }
                                        el.click();
                                        return `${tag}:${t}`;
                                    }
                                }
                            }
                            return null;
                        }""")
                        print(f"[as] srebro click: {clicked_label}")
                        page.wait_for_timeout(2000)
                        _wait_prices(10)
                        for k, v in _parse_zlatara_as_html(page.content()).items():
                            out.setdefault(k, v)

                    if "phil1oz" not in out:
                        # Also try clicking "Svi proizvodi" / resetting Argor-Heraeus filter (Bečka Filharmonija is Münze Österreich)
                        reset_label = page.evaluate("""() => {
                            const cands = Array.from(document.querySelectorAll('button, [role="tab"], label, li, span, a'));
                            for (const el of cands) {
                                const t = (el.innerText || el.textContent || '').trim();
                                if (/^(svi|svi\s+proizvodi|svi\s+proizvođači|svi\s+zlatnici|münze|munze)/i.test(t) && el.children.length <= 1) {
                                    const tag = el.tagName.toLowerCase();
                                    const href = el.getAttribute('href') || '';
                                    if (tag === 'a' && href && !href.startsWith('#') && !/brzi-cenovnik/i.test(href)) continue;
                                    el.click();
                                    return `${tag}:${t}`;
                                }
                            }
                            return null;
                        }""")
                        print(f"[as] reset/silver click: {reset_label}")
                        page.wait_for_timeout(2000)
                        _wait_prices(8)
                        for k, v in _parse_zlatara_as_html(page.content()).items():
                            out.setdefault(k, v)
                except Exception as exc_s:
                    print(f"[as] srebro step error: {exc_s}")

            if len(out) < 4:
                try:
                    diag = page.evaluate("""() => {
                        const philRow = Array.from(document.querySelectorAll('tr')).find(tr => /filharmon/i.test(tr.innerText || ''));
                        return {
                            url: location.href,
                            philRow: philRow ? (philRow.innerText || '').replace(/\s+/g, ' ').slice(0, 320) : null,
                            silverBtns: Array.from(document.querySelectorAll('button, [role="tab"], label, a'))
                                .map(e => `${e.tagName.toLowerCase()}:${(e.innerText || '').trim()}:${e.getAttribute('href') || ''}`)
                                .filter(t => /srebr|filharmon|münze|munze|svi/i.test(t) && !/zlato\s+i\s+srebro/i.test(t))
                                .slice(0, 15)
                        };
                    }""")
                    print("[as] diag:", diag)
                except Exception:
                    pass

            browser.close()
    except Exception as exc:
        print(f"[as] playwright error: {exc}")
    return out


def fetch_zlatara_as_all() -> dict[str, tuple[int, int]]:
    """Fetch Zlatara AS brzi-cenovnik prices (static HTML first, Playwright JS fallback)."""
    url = "https://www.zlatara-as.rs/investiciono-zlato/brzi-cenovnik/"
    out: dict[str, tuple[int, int]] = {}
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        if r.ok:
            out.update(_parse_zlatara_as_html(r.text))
        else:
            print(f"[as] HTTP {r.status_code} for {url}")
    except Exception as exc:
        print(f"[as] static fetch error: {exc}")

    if len(out) < 4:
        print(f"[as] static got {len(out)}/4, switching to Playwright for JS prices...")
        pw_out = _fetch_zlatara_as_playwright(url)
        for k, v in pw_out.items():
            out.setdefault(k, v)

    for key in ("ah5", "ah10", "ah1oz", "phil1oz"):
        if key not in out:
            print(f"[as] miss for {key}")
    return out


def fetch_spot_and_fx() -> dict:
    spot = {}
    try:
        r = requests.get("https://api.gold-api.com/price/XAU", headers=HEADERS, timeout=10)
        if r.ok and isinstance(r.json().get("price"), (int, float)):
            spot["xau"] = round(float(r.json()["price"]), 2)
    except Exception:
        pass
    try:
        r = requests.get("https://api.gold-api.com/price/XAG", headers=HEADERS, timeout=10)
        if r.ok and isinstance(r.json().get("price"), (int, float)):
            spot["xag"] = round(float(r.json()["price"]), 2)
    except Exception:
        pass

    try:
        r = requests.get("https://data-asg.goldprice.org/dbXRates/USD", headers=HEADERS, timeout=10)
        if r.ok:
            items = r.json().get("items") or []
            if items:
                it0 = items[0]
                if "xau" not in spot and it0.get("xauPrice"):
                    spot["xau"] = round(float(it0["xauPrice"]), 2)
                if "xag" not in spot and it0.get("xagPrice"):
                    spot["xag"] = round(float(it0["xagPrice"]), 2)
                if it0.get("xauClose"):
                    spot["xauPrev"] = round(float(it0["xauClose"]), 2)
                if it0.get("xagClose"):
                    spot["xagPrev"] = round(float(it0["xagClose"]), 2)
    except Exception:
        pass

    if "xau" not in spot:
        try:
            r = requests.get("https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/xau.json", timeout=10)
            if r.ok and r.json().get("xau", {}).get("usd"):
                spot["xau"] = round(float(r.json()["xau"]["usd"]), 2)
        except Exception:
            pass

    if "xag" not in spot:
        try:
            r = requests.get("https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/xag.json", timeout=10)
            if r.ok and r.json().get("xag", {}).get("usd"):
                spot["xag"] = round(float(r.json()["xag"]["usd"]), 2)
        except Exception:
            pass

    try:
        r = requests.get("https://open.er-api.com/v6/latest/EUR", headers=HEADERS, timeout=10)
        if r.ok:
            rates = r.json().get("rates") or {}
            if rates.get("USD"):
                spot["eurUsd"] = round(float(rates["USD"]), 4)
            if rates.get("RSD"):
                spot["eurRsd"] = round(float(rates["RSD"]), 2)
            if spot.get("eurUsd") and spot.get("eurRsd"):
                spot["usdRsd"] = round(spot["eurRsd"] / spot["eurUsd"], 2)
    except Exception:
        pass

    return spot




def fetch_market_news(max_items: int = 6) -> list[dict]:
    """Fetch latest gold & silver headlines from Bloomberg & open metals RSS feeds."""
    feeds = [
        ("Bloomberg", "https://news.google.com/rss/search?q=site:bloomberg.com+(gold+OR+silver)+when:7d&hl=en-US&gl=US&ceid=US:en"),
        ("Kitco", "https://news.google.com/rss/search?q=site:kitco.com+(gold+OR+silver)+when:5d&hl=en-US&gl=US&ceid=US:en"),
        ("Berza", "https://news.google.com/rss/search?q=(gold+price+OR+silver+price)+(Fed+OR+COMEX+OR+dollar)+when:3d&hl=en-US&gl=US&ceid=US:en"),
    ]
    items: list[dict] = []
    seen_titles: set[str] = set()

    for default_source, feed_url in feeds:
        if len(items) >= max_items:
            break
        try:
            r = requests.get(feed_url, headers=HEADERS, timeout=12)
            if not r.ok:
                continue
            root = ET.fromstring(r.content)
            for item in root.findall("./channel/item"):
                raw_title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                pub_raw = (item.findtext("pubDate") or "").strip()
                src_el = item.find("source")
                src_name = (src_el.text or "").strip() if src_el is not None and src_el.text else default_source
                if not raw_title or not link:
                    continue
                # Strip trailing " - Source Name" added by Google News RSS
                clean_title = re.sub(r"\s+[\-–|]\s+[^\-–|]{2,40}$", "", html_lib.unescape(raw_title)).strip()
                norm_key = re.sub(r"\W+", "", clean_title.lower())[:50]
                if not clean_title or norm_key in seen_titles:
                    continue
                seen_titles.add(norm_key)
                if len(clean_title) > 110:
                    clean_title = clean_title[:107].rstrip() + "..."
                time_str = ""
                if pub_raw:
                    try:
                        dt_pub = parsedate_to_datetime(pub_raw)
                        if dt_pub.tzinfo is not None:
                            dt_pub = dt_pub.astimezone(ZoneInfo("Europe/Belgrade"))
                        time_str = dt_pub.strftime("%H:%M")
                    except Exception:
                        m_t = re.search(r"(\d{2}:\d{2})", pub_raw)
                        if m_t:
                            time_str = m_t.group(1)
                if "bloomberg" in src_name.lower():
                    src_name = "Bloomberg"
                elif "kitco" in src_name.lower():
                    src_name = "Kitco"
                items.append({
                    "title": clean_title,
                    "source": src_name[:24],
                    "url": link,
                    "time": time_str,
                })
                if len(items) >= max_items:
                    break
        except Exception:
            continue

    return items

def main():
    data = json.loads(PODACI_PATH.read_text(encoding="utf-8"))
    dealers = data.get("dealers", {})

    gaga_prices = fetch_gaga_all()
    as_prices = fetch_zlatara_as_all()
    targets = {
        "ah5": {
            "tavex": (fetch_tavex_product, "https://tavex.rs/zlato/zlatna-poluga-5g-argor-heraeus/", 45000, 140000),
            "zs": (fetch_zlatni_standard_product, "https://zlatnistandard.rs/proizvod/argor-heraeus-5g-zlatna-plocica/", 45000, 140000),
        },
        "ah10": {
            "tavex": (fetch_tavex_product, "https://tavex.rs/zlato/zlatna-poluga-10g-argor-heraeus/", 90000, 260000),
            "zs": (fetch_zlatni_standard_product, "https://zlatnistandard.rs/proizvod/argor-heraeus-10g-zlatna-plocica/", 90000, 260000),
        },
        "ah1oz": {
            "tavex": (fetch_tavex_product, "https://tavex.rs/zlato/zlatna-poluga-1oz-argor-heraeus/", 260000, 750000),
            "zs": (fetch_zlatni_standard_product, "https://zlatnistandard.rs/proizvod/argor-heraeus-1-oz-zlatna-poluga/", 260000, 750000),
        },
        "phil1oz": {
            "tavex": (fetch_tavex_product, "https://tavex.rs/srebro/1-unce-austrijska-filharmonija/", 3500, 25000),
            "zs": None,  # Zlatni Standard nema srebrnjak Filharmoniju 1 oz u ponudi
        },
    }

    for prod_key, prod_targets in targets.items():
        rows = dealers.get(prod_key, [])
        for row in rows:
            rid = row.get("id")
            if rid == "as":
                if prod_key in as_prices:
                    row["sell"], row["buy"] = as_prices[prod_key]
                    row["stale"] = False
                    row["unavailable"] = False
                    row.pop("note", None)
                elif row.get("sell") and row.get("buy"):
                    row["stale"] = True
                else:
                    row["sell"] = None
                    row["buy"] = None
                    row["stale"] = False
                    row["unavailable"] = True
                    row["note"] = "Cena na upit"
                continue
            if rid == "gaga":
                if prod_key in gaga_prices:
                    row["sell"], row["buy"] = gaga_prices[prod_key]
                    row["stale"] = False
                    row["unavailable"] = False
                    row.pop("note", None)
                else:
                    row["stale"] = True
                continue
            t = prod_targets.get(rid)
            if t is None:
                row["sell"] = None
                row["buy"] = None
                row["stale"] = False
                row["unavailable"] = True
                row["note"] = "Nema u ponudi"
                continue
            fn, url, min_v, max_v = t
            pair = fn(url, min_v, max_v)
            if pair:
                row["sell"], row["buy"] = pair
                row["stale"] = False
                row["unavailable"] = False
                row.pop("note", None)
            else:
                row["stale"] = True

    spot = fetch_spot_and_fx()
    if spot:
        prev_spot = data.get("spot") if isinstance(data.get("spot"), dict) else {}
        prev_spot.update(spot)
        data["spot"] = prev_spot

    now_dt = datetime.now(ZoneInfo("Europe/Belgrade"))
    xau_val = spot.get("xau") if spot else None
    xag_val = spot.get("xag") if spot else None
    if isinstance(xau_val, (int, float)) and isinstance(xag_val, (int, float)):
        hist = data.get("history") if isinstance(data.get("history"), dict) else {}
        hourly = hist.get("hourly") if isinstance(hist.get("hourly"), list) else []
        daily = hist.get("daily") if isinstance(hist.get("daily"), list) else []

        hour_key = now_dt.strftime("%Y-%m-%dT%H:00")
        hourly = [p for p in hourly if isinstance(p, dict) and p.get("ts") != hour_key]
        hourly.append({"ts": hour_key, "xau": round(float(xau_val), 2), "xag": round(float(xag_val), 2)})
        hourly.sort(key=lambda p: str(p.get("ts", "")))
        hourly = hourly[-72:]

        day_key = now_dt.strftime("%Y-%m-%d")
        daily = [p for p in daily if isinstance(p, dict) and p.get("date") != day_key]
        daily.append({"date": day_key, "xau": round(float(xau_val), 2), "xag": round(float(xag_val), 2)})
        daily.sort(key=lambda p: str(p.get("date", "")))
        daily = daily[-35:]

        data["history"] = {"hourly": hourly, "daily": daily}

    news_items = fetch_market_news()
    if news_items:
        data["news"] = news_items

    now_bg = datetime.now(ZoneInfo("Europe/Belgrade")).strftime("%d.%m.%Y %H:%M")
    data["updated"] = now_bg
    PODACI_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Azurirano:", now_bg, "gaga:", gaga_prices, "as:", as_prices, "spot:", spot)


if __name__ == "__main__":
    main()
