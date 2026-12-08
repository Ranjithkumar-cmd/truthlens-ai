import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import requests
import xml.etree.ElementTree as ET
from urllib.parse import quote

try:
    from ddgs import DDGS
except ImportError:
    try:
        from duckduckgo_search import DDGS
    except ImportError:
        DDGS = None


def clean_html(raw_html):
    return re.sub(r"<[^>]+>", "", raw_html or "").strip()


def clean_search_query(q):
    cleaned = re.sub(
        r"^(who is the|what is the|when did|where is|explain|discuss|tell me about|give me|find the)\s+",
        "",
        q.strip(),
        flags=re.IGNORECASE
    )
    return cleaned.rstrip("?.!")


def get_system_clock_evidence():
    now = datetime.now()
    return {
        "source": "Live System Clock (Verified OS Time)",
        "url": "#system-clock",
        "content": (
            f"Today's Exact Date: {now.strftime('%A, %B %d, %Y')} "
            f"(DD/MM/YYYY: {now.strftime('%d/%m/%Y')}) | "
            f"Current Local Time: {now.strftime('%I:%M %p')} | "
            f"Current Year: {now.year}"
        )
    }


def classify_query(user_query):
    """
    Zero-API Smart Query Router: routes each query to its exact optimal verification track
    so math/CS never get news noise and live daily rates never get stale 2024 web caches.
    """
    q_lower = user_query.lower().strip()

    clock_keywords = [
        "today's date", "todays date", "what is the date", "current date",
        "what day is today", "current time", "what time is it"
    ]
    if any(k in q_lower for k in clock_keywords):
        return "CLOCK"

    # 1. Pure Math / Algebra / Aptitude track (ZERO web/news noise)
    math_patterns = [
        r"\\frac", r"\^2", r"\^3", r"\bsqrt\b", r"\b[a-z]\s*\+\s*1/[a-z]",
        r"\bfind the value of\b", r"\bsolve for\b", r"\bsimplify\b", r"\bfactori[sz]e\b",
        r"\bderivative of\b", r"\bintegral of\b", r"\bdifferentiate\b", r"\bintegrate\b",
        r"\bquadratic equation\b", r"\bpolynomial\b", r"\bprobability of\b",
        r"\bpermutation\b", r"\bcombination\b", r"\bmatrix\b", r"\bdeterminant\b",
        r"\bsimple interest\b", r"\bcompound interest\b", r"\bhcf\b", r"\blcm\b"
    ]
    if any(re.search(p, q_lower) for p in math_patterns):
        return "MATH"

    # 2. Live Daily Prices / Rates / Weather / Live Scores track
    live_daily_triggers = [
        "gold rate", "gold price", "silver rate", "silver price", "petrol price", "diesel price",
        "stock price", "share price", "sensex", "nifty", "bitcoin", "exchange rate", "usd to inr",
        "weather", "temperature", "match score", "cricket score", "ipl score", "rate today", "price today"
    ]
    if any(w in q_lower for w in live_daily_triggers):
        return "LIVE_DAILY"

    # 3. Broad Daily News track
    if any(k in q_lower for k in ["current affairs", "latest news", "today news", "headlines"]):
        return "NEWS"

    # 4. Pure Academic / CS / Engineering Syllabus track (Wikipedia + arXiv only, zero news noise)
    academic_cs_triggers = [
        "functional dependenc", "armstrong", "normalization", "1nf", "2nf", "3nf", "bcnf",
        "dbms", "acid properties", "two-phase locking", "2pl", "serializability", "deadlock",
        "operating system", "page replacement", "virtual memory", "cpu scheduling", "semaphore",
        "osi model", "tcp/ip", "subnetting", "routing algorithm", "dijkstra", "data structure",
        "binary tree", "b-tree", "linked list", "hash table", "time complexity", "big o",
        "dynamic programming", "software testing", "black box testing", "white box testing",
        "polymorphism", "inheritance", "encapsulation", "servlet", "jdbc", "spring boot",
        "turing machine", "finite automata", "compiler design", "context free grammar",
        "backpropagation", "gradient descent", "convolutional neural", "decision tree"
    ]
    if any(w in q_lower for w in academic_cs_triggers):
        return "ACADEMIC"

    return "GENERAL"


def _clean_wikitext_value(val):
    val = re.sub(r"<ref[^>]*>.*?</ref>", "", val, flags=re.DOTALL | re.IGNORECASE)
    val = re.sub(r"<ref[^/]*/>", "", val, flags=re.IGNORECASE)
    val = re.sub(r"<!--.*?-->", "", val, flags=re.DOTALL)
    val = re.sub(
        r"\{\{(?:start date|birth date|end date)[^|}]*\|(\d{4})\|(\d{1,2})\|(\d{1,2})[^}]*\}\}",
        r"\1-\2-\3",
        val,
        flags=re.IGNORECASE
    )
    val = re.sub(
        r"\{\{(?:plainlist|ubl|unbulleted list|flatlist|hlist|nowrap|small|abbr)\s*\|",
        " ",
        val,
        flags=re.IGNORECASE
    )
    val = re.sub(r"\[\[[^|\]]+\|([^\]]+)\]\]", r"\1", val)
    val = re.sub(r"\[\[([^\]]+)\]\]", r"\1", val)
    for _ in range(3):
        val = re.sub(r"\{\{[^{}]*\}\}", "", val)
    val = val.replace("}}", " ")
    val = re.sub(r"<br\s*/?>", ", ", val, flags=re.IGNORECASE)
    val = re.sub(r"\n\s*\*\s*", ", ", val)
    val = re.sub(r"'{2,}", "", val)
    val = re.sub(r"\s+", " ", val).strip(" |,;:*")
    return val


def _extract_infobox_facts(wikitext):
    if not wikitext:
        return ""

    start_match = re.search(r"\{\{\s*Infobox", wikitext, flags=re.IGNORECASE)
    block = wikitext[start_match.start():start_match.start() + 5000] if start_match else wikitext[:4500]

    important_keys = {
        "incumbent", "incumbentsince", "party", "political_party", "otherparty",
        "office", "term_start", "predecessor", "chief_minister", "minister",
        "member_parties", "opposition_party", "opposition_leader", "status",
        "born", "birth_name", "leader", "president", "ceo", "founder",
        "winner", "champions", "date_formed", "elected", "constituency", "alliance"
    }

    facts = []
    entries = re.split(r"\n\s*\|", block)
    for entry in entries[1:]:
        m = re.match(r"^\s*([a-zA-Z0-9_ ]+?)\s*=\s*(.+)$", entry, flags=re.DOTALL)
        if not m:
            continue
        raw_key = m.group(1).strip()
        norm_key = raw_key.lower().replace(" ", "_")
        if norm_key in important_keys or any(
            k in norm_key for k in ("party", "incumbent", "term_start", "predecessor", "opposition", "member_part", "alliance")
        ):
            clean_val = _clean_wikitext_value(m.group(2))
            if clean_val and len(clean_val) <= 180:
                facts.append(f"{raw_key}: {clean_val}")
        if len(facts) >= 14:
            break
    return " | ".join(facts)


def search_bing_news_rss(query_text, limit=5):
    """
    Free keyless Bing News RSS: returns full rich descriptions containing exact live prices,
    dates, and facts (much richer than Google News headline-only RSS).
    """
    results = []
    if not query_text.strip():
        return results
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    }
    try:
        rss_url = f"https://www.bing.com/news/search?q={quote(query_text)}&format=rss&mkt=en-IN"
        res = requests.get(rss_url, headers=headers, timeout=8)
        root = ET.fromstring(res.text)
        for item in root.findall(".//item")[:limit]:
            title = (item.findtext("title", "") or "").strip()
            desc = clean_html(item.findtext("description", ""))
            pub_date = (item.findtext("pubDate", "") or "")[:16]
            link = (item.findtext("link", "") or "").strip()
            if title:
                results.append({
                    "source": f"Bing Live News ({pub_date})",
                    "url": link or "#news",
                    "content": f"[Published: {pub_date}] {title} — {desc[:600]}"
                })
    except Exception:
        pass
    return results


def search_web_ddgs(query_text, max_results=4, timelimit=None):
    results = []
    if DDGS is None or not query_text.strip():
        return results
    try:
        try:
            client = DDGS(timeout=10)
        except TypeError:
            client = DDGS()

        kwargs = {"region": "in-en", "max_results": max_results}
        if timelimit:
            kwargs["timelimit"] = timelimit

        try:
            hits = client.text(query_text, **kwargs)
        except TypeError:
            kwargs.pop("timelimit", None)
            hits = client.text(query_text, **kwargs)

        for h in hits or []:
            title = h.get("title", "").strip()
            body = h.get("body", "").strip()
            href = h.get("href", "").strip()
            if title and body:
                results.append({
                    "source": f"Web Search: {title[:65]}",
                    "url": href or "#web",
                    "content": f"{title} — {body[:900]}"
                })
    except Exception:
        pass
    return results


def search_ddgs_news(query_text, max_results=4, timelimit="d"):
    results = []
    if DDGS is None or not query_text.strip():
        return results
    try:
        try:
            client = DDGS(timeout=10)
        except TypeError:
            client = DDGS()

        try:
            hits = client.news(query_text, region="in-en", timelimit=timelimit, max_results=max_results)
        except TypeError:
            hits = client.news(query_text, region="in-en", max_results=max_results)

        for h in hits or []:
            title = h.get("title", "").strip()
            body = h.get("body", "").strip()
            date_str = str(h.get("date", ""))[:16]
            src_name = h.get("source", "News")
            href = h.get("url", "").strip()
            if title:
                results.append({
                    "source": f"Fresh News ({src_name}, {date_str})",
                    "url": href or "#news",
                    "content": f"[Published: {date_str}] {title} — {body[:900]}"
                })
    except Exception:
        pass
    return results


def search_wikipedia_snippet(query_text, limit=2):
    results = []
    headers = {"User-Agent": "DualAgentVerifier/17.0 (Academic Research)"}
    search_term = clean_search_query(query_text)
    if not search_term:
        return results

    try:
        search_res = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": search_term,
                "format": "json",
                "srlimit": limit
            },
            headers=headers,
            timeout=10
        ).json()

        hits = search_res.get("query", {}).get("search", [])
        if not hits:
            return results

        titles = [h["title"] for h in hits[:limit]]
        snippets_map = {h["title"]: clean_html(h.get("snippet", "")) for h in hits[:limit]}

        page_res = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "prop": "extracts|revisions",
                "exintro": True,
                "explaintext": True,
                "rvprop": "content",
                "rvsection": 0,
                "rvslots": "main",
                "titles": "|".join(titles),
                "format": "json"
            },
            headers=headers,
            timeout=10
        ).json()

        pages = page_res.get("query", {}).get("pages", {})
        by_title = {p.get("title", ""): p for p in pages.values()}

        for title in titles:
            p = by_title.get(title, {})
            intro_text = (p.get("extract", "") or "").strip()
            wikitext = ""
            revs = p.get("revisions") or []
            if revs:
                wikitext = revs[0].get("slots", {}).get("main", {}).get("*", "") or revs[0].get("*", "")

            infobox_str = _extract_infobox_facts(wikitext)
            parts = []
            if infobox_str:
                parts.append(f"INFOBOX FACTS: {infobox_str}")
            if snippets_map.get(title):
                parts.append(f"SEARCH LEAD: {snippets_map[title]}")
            if intro_text:
                parts.append(f"ARTICLE SUMMARY: {intro_text[:1800]}")

            results.append({
                "source": f"Wikipedia: {title}",
                "url": f"https://en.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}",
                "content": "\n".join(parts).strip()
            })
    except Exception:
        pass
    return results


def search_arxiv_snippet(query_text):
    results = []
    try:
        clean_q = re.sub(
            r"\b(explain|discuss|marks|detail|suitable|examples|concept of)\b",
            "",
            query_text,
            flags=re.IGNORECASE
        ).strip()
        if not clean_q:
            return results
        arxiv_url = f"http://export.arxiv.org/api/query?search_query=all:{quote(clean_q)}&start=0&max_results=2"
        res = requests.get(arxiv_url, timeout=10)
        root = ET.fromstring(res.text)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall("atom:entry", ns)[:2]:
            title = (entry.findtext("atom:title", "", ns) or "").strip().replace("\n", " ")
            summary = (entry.findtext("atom:summary", "", ns) or "").strip().replace("\n", " ")
            link = entry.findtext("atom:id", "", ns) or "https://arxiv.org"
            if title and summary:
                results.append({
                    "source": f"arXiv Research: {title[:70]}",
                    "url": link,
                    "content": f"Title: {title}. Abstract: {summary[:1000]}"
                })
    except Exception:
        pass
    return results


def search_live_news_snippet(query_text, limit=4, recent_days=None):
    results = []
    q_lower = query_text.lower()
    is_broad_news = any(k in q_lower for k in ["current affairs", "latest news", "today news", "headlines"])

    try:
        if is_broad_news:
            rss_url = "https://news.google.com/rss?hl=en-IN&gl=IN&ceid=IN:en"
            limit = 6
        else:
            clean_term = clean_search_query(query_text)
            if recent_days:
                clean_term = f"{clean_term} when:{recent_days}d"
            rss_url = f"https://news.google.com/rss/search?q={quote(clean_term)}&hl=en-IN&gl=IN&ceid=IN:en"

        res = requests.get(rss_url, timeout=10)
        root = ET.fromstring(res.text)
        for item in root.findall(".//item")[:limit]:
            title = item.findtext("title", "")
            pub_date = item.findtext("pubDate", "")
            link = item.findtext("link", "")
            desc = clean_html(item.findtext("description", ""))
            if title:
                results.append({
                    "source": f"Google Live News ({pub_date[:16]})",
                    "url": link,
                    "content": f"[Published: {pub_date[:16]}] {title} — {desc[:300]}"
                })
    except Exception:
        pass
    return results


def _dedupe(items, max_items):
    unique = []
    seen = set()
    for ev in items:
        key = ev["source"] + ev["content"][:60]
        if key not in seen:
            seen.add(key)
            unique.append(ev)
        if len(unique) >= max_items:
            break
    return unique


def _filter_and_rank_fresh(items, current_year, month_abbr):
    """
    For live daily rates (gold, petrol, stocks): removes stale 2022–2025 cached pages
    that lack the current year, and bubbles current-month/current-year items to the top.
    """
    year_str = str(current_year)
    old_years = [str(y) for y in range(2020, current_year)]

    fresh_top = []
    neutral = []
    for ev in items:
        text = f"{ev.get('source', '')} {ev.get('content', '')}"
        has_curr = year_str in text
        has_old = any(oy in text for oy in old_years)
        if has_old and not has_curr:
            continue  # Drop stale 2023/2024/2025 cached rate pages!
        if has_curr and (month_abbr.lower() in text.lower() or "bing live news" in ev.get("source", "").lower()):
            fresh_top.append(ev)
        elif has_curr:
            fresh_top.append(ev)
        else:
            neutral.append(ev)
    return fresh_top + neutral


def _collect_futures(futs):
    out = []
    for f in futs:
        try:
            out.extend(f.result(timeout=12))
        except Exception:
            pass
    return out


def fetch_evidence_for_claims(atomic_claims, user_query, custom_context="", search_queries=None):
    """Zero-API Smart Routed Retriever: clean domain-specific evidence with zero cross-contamination."""
    base_evidence = [get_system_clock_evidence()]

    if custom_context and custom_context.strip():
        base_evidence.append({
            "source": "User Reference Document",
            "url": "#custom-context",
            "content": custom_context.strip()
        })

    route = classify_query(user_query)
    now = datetime.now()
    current_year = now.year
    month_abbr = now.strftime("%b")
    today_str = now.strftime("%d %B %Y").lstrip("0")
    clean_topic = clean_search_query(user_query)

    # TRACK 1: CLOCK ONLY
    if route == "CLOCK":
        return base_evidence

    # TRACK 2: PURE MATH / APTITUDE (Zero Web/News Noise!)
    if route == "MATH":
        base_evidence.append({
            "source": "Mathematical & Symbolic Verification Protocol",
            "url": "#math-verifier",
            "content": (
                "Domain Router classified this as a Mathematical/Logical problem. "
                "Web/news search intentionally disabled to prevent irrelevant headline noise. "
                "Verify every step, domain constraint, identity, and numerical value independently from first principles."
            )
        })
        return base_evidence

    # TRACK 3: BROAD DAILY NEWS
    if route == "NEWS":
        with ThreadPoolExecutor(max_workers=3) as executor:
            f_bing = executor.submit(search_bing_news_rss, f"India world latest news {today_str}", 5)
            f_gnews = executor.submit(search_live_news_snippet, user_query, 5)
            f_ddg = executor.submit(search_ddgs_news, f"India world news {today_str}", 4, "d")
            combined = _collect_futures([f_bing, f_gnews, f_ddg])
        return _dedupe(base_evidence + combined, 10)

    # TRACK 4: LIVE DAILY RATES / PRICES / WEATHER (Bing News RSS + Fresh News + Stale-2024 Filter)
    if route == "LIVE_DAILY":
        dated_query = f"{clean_topic} {today_str}"
        month_query = f"{clean_topic} {now.strftime('%B %Y')}"
        with ThreadPoolExecutor(max_workers=6) as executor:
            f_bing_1 = executor.submit(search_bing_news_rss, dated_query, 5)
            f_bing_2 = executor.submit(search_bing_news_rss, month_query, 4)
            f_ddg_news = executor.submit(search_ddgs_news, dated_query, 4, "d")
            f_gnews = executor.submit(search_live_news_snippet, dated_query, 4, 2)
            f_web_d = executor.submit(search_web_ddgs, dated_query, 4, "d")

            raw_news = _collect_futures([f_bing_1, f_bing_2, f_ddg_news, f_gnews])
            raw_web = _collect_futures([f_web_d])

        ranked_news = _filter_and_rank_fresh(raw_news, current_year, month_abbr)
        ranked_web = _filter_and_rank_fresh(raw_web, current_year, month_abbr)
        return _dedupe(base_evidence + ranked_news[:7] + ranked_web[:3], 11)

    # TRACK 5: PURE ACADEMIC / CS SYLLABUS (Wikipedia + arXiv ONLY — Zero News Noise!)
    if route == "ACADEMIC":
        with ThreadPoolExecutor(max_workers=4) as executor:
            f_wiki = executor.submit(search_wikipedia_snippet, user_query, 3)
            f_arxiv = executor.submit(search_arxiv_snippet, user_query)
            wiki_res = _dedupe(_collect_futures([f_wiki]), 3)
            arxiv_res = _dedupe(_collect_futures([f_arxiv]), 2)
        return _dedupe(base_evidence + wiki_res + arxiv_res, 7)

    # TRACK 6: GENERAL & CURRENT AFFAIRS (Wikipedia Infobox + Bing News + Web + Google News)
    q_lower = user_query.lower()
    is_temporal = any(w in q_lower for w in ["current", "present", "now", "incumbent", "who is", "latest", str(current_year)])
    queries_to_run = [q for q in (search_queries or []) if q and q.strip()]

    with ThreadPoolExecutor(max_workers=8) as executor:
        wiki_futs = [executor.submit(search_wikipedia_snippet, user_query, 2)]
        if is_temporal:
            wiki_futs.append(executor.submit(search_wikipedia_snippet, f"{clean_topic} incumbent", 1))
        for sq in queries_to_run[:1]:
            wiki_futs.append(executor.submit(search_wikipedia_snippet, sq, 1))

        bing_query = f"{clean_topic} {current_year}" if is_temporal else clean_topic
        bing_futs = [executor.submit(search_bing_news_rss, bing_query, 4)]

        web_tl = "y" if is_temporal else None
        web_futs = [
            executor.submit(search_web_ddgs, f"{clean_topic} {current_year}" if is_temporal else user_query, 3, web_tl)
        ]
        for sq in queries_to_run[:1]:
            web_futs.append(executor.submit(search_web_ddgs, sq, 2, web_tl))

        gnews_futs = [
            executor.submit(search_live_news_snippet, bing_query, 2)
        ]

        wiki_res = _dedupe(_collect_futures(wiki_futs), 4)
        bing_res = _dedupe(_collect_futures(bing_futs), 3)
        web_res = _dedupe(_collect_futures(web_futs), 3)
        gnews_res = _dedupe(_collect_futures(gnews_futs), 2)

    return _dedupe(base_evidence + wiki_res + bing_res + web_res + gnews_res, 12)


def fetch_followup_evidence(verifications, followup_queries=None):
    """2nd-Hop Entity Retrieval: fetches Wikipedia Infobox + Bing Live News + Web profiles."""
    queries = [str(q).strip() for q in (followup_queries or []) if str(q).strip()]

    if not queries:
        for v in verifications:
            if v.get("status") != "SUPPORTED":
                corr = str(v.get("correction", "")).strip()
                if corr:
                    names = re.findall(r"\b(?:[A-Z]\.\s*)*[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3}\b", corr)
                    filtered = [n for n in names if n.lower() not in {"the", "in", "on", "may", "june", "july", "april", "march", "january", "february", "august", "september", "october", "november", "december"}]
                    queries.append(f"{filtered[0]} {datetime.now().year}" if filtered else corr[:100])

    if not queries:
        return []

    with ThreadPoolExecutor(max_workers=6) as executor:
        wiki_futs = [executor.submit(search_wikipedia_snippet, q, 2) for q in queries[:2]]
        bing_futs = [executor.submit(search_bing_news_rss, q, 3) for q in queries[:2]]
        web_futs = [executor.submit(search_web_ddgs, q, 2, "y") for q in queries[:2]]

        wiki_res = _dedupe(_collect_futures(wiki_futs), 2)
        bing_res = _dedupe(_collect_futures(bing_futs), 3)
        web_res = _dedupe(_collect_futures(web_futs), 2)

    return _dedupe(wiki_res + bing_res + web_res, 5)