"""Free source retrieval: Wikipedia API + DuckDuckGo HTML. No API key needed."""
from __future__ import annotations
import html as html_mod
import json
import re
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

UA = {"User-Agent": "BuktiBrief/0.1 (Future AGI Hacks research agent; contact via GitHub)"}
TIMEOUT = 20


@dataclass
class Source:
    title: str
    url: str
    text: str
    origin: str  # "wikipedia" | "duckduckgo"
    sentences: list[str] = field(default_factory=list)

    def __post_init__(self):
        if not self.sentences:
            self.sentences = split_sentences(self.text)


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", text)
    return [p.strip() for p in parts if len(p.strip()) >= 40]


def _get(url: str, attempts: int = 3) -> bytes:
    """GET with retry/backoff: transient retrieval failure must not silently
    turn into 'zero sources' (eval q07/q10 failure mode)."""
    last: Exception | None = None
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return resp.read()
        except Exception as exc:  # network flake, 429, 5xx: back off and retry
            last = exc
            if i < attempts - 1:
                time.sleep(1.5 * (i + 1))
    raise last  # type: ignore[misc]


def wikipedia_search(query: str, limit: int = 4) -> list[Source]:
    """Search Wikipedia, then fetch plain-text extracts for the top hits in
    ONE multi-title request (fewer calls = less rate-limit flakiness)."""
    q = urllib.parse.urlencode({
        "action": "query", "list": "search", "srsearch": query,
        "format": "json", "srlimit": limit,
    })
    data = json.loads(_get(f"https://en.wikipedia.org/w/api.php?{q}"))
    titles = [hit["title"] for hit in data.get("query", {}).get("search", [])]
    if not titles:
        return []
    q2 = urllib.parse.urlencode({
        "action": "query", "prop": "extracts", "explaintext": 1,
        "exsectionformat": "plain", "exlimit": "max",
        "titles": "|".join(titles), "format": "json",
    })
    page = json.loads(_get(f"https://en.wikipedia.org/w/api.php?{q2}"))
    by_title = {p.get("title"): p
                for p in page.get("query", {}).get("pages", {}).values()}
    sources: list[Source] = []
    for title in titles:  # preserve search ranking
        extract = ((by_title.get(title) or {}).get("extract") or "").strip()
        if len(extract) < 200:
            continue
        url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(
            title.replace(" ", "_"))
        sources.append(Source(title=title, url=url,
                              text=extract[:12000], origin="wikipedia"))
    return sources


def duckduckgo_search(query: str, limit: int = 5) -> list[Source]:
    """DuckDuckGo HTML endpoint; snippets become short sources (labelled as such)."""
    q = urllib.parse.urlencode({"q": query})
    try:
        raw = _get(f"https://html.duckduckgo.com/html/?{q}").decode("utf-8", "replace")
    except Exception:
        return []
    sources: list[Source] = []
    for m in re.finditer(
        r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?'
        r'class="result__snippet"[^>]*>(.*?)</a>',
        raw, re.S,
    ):
        url, title, snippet = m.groups()
        clean = lambda s: html_mod.unescape(re.sub(r"<[^>]+>", "", s)).strip()
        snippet = clean(snippet)
        if len(snippet) < 60:
            continue
        if "uddg=" in url:
            url = urllib.parse.unquote(url.split("uddg=", 1)[1].split("&")[0])
        sources.append(Source(title=clean(title), url=url, text=snippet, origin="duckduckgo"))
        if len(sources) >= limit:
            break
    return sources


_QUESTION_WORDS = {"what", "when", "where", "why", "which", "who", "whom",
                   "how", "does", "did", "is", "are", "was", "were", "the",
                   "a", "an", "of", "in", "on", "and", "or", "to", "its",
                   "it", "as", "by", "for", "with"}


def query_variants(query: str) -> list[str]:
    """Search-engine-friendly reformulations of a natural question.

    A raw question ("Which planet is known as the Red Planet and why?")
    retrieves poorly; the capitalised phrase ("Red Planet") and the
    content-token query ("planet known red") retrieve the right article.
    Variants are tried until enough sources are gathered."""
    variants = [query]
    phrases = re.findall(r"\b(?:[A-Z][a-z]+\s+)+[A-Z][a-z]+\b", query)
    variants += [p.strip() for p in phrases]
    entities = re.findall(r"\b[A-Z][a-z]+\b", query)
    if entities:
        variants.append(" ".join(dict.fromkeys(entities)))
    content = [t for t in re.findall(r"[a-z0-9]+", query.lower())
               if t not in _QUESTION_WORDS and len(t) > 2]
    if content:
        variants.append(" ".join(dict.fromkeys(content)))
    seen, out = set(), []
    for v in variants:
        if v and v.lower() not in seen:
            seen.add(v.lower())
            out.append(v)
    return out


def gather_sources(query: str, wiki_limit: int = 4, ddg_limit: int = 5) -> list[Source]:
    """Gather from query variants with dedupe; keep going while coverage is
    thin (<3 sources) so one bad query/flaky request cannot zero the run."""
    sources: list[Source] = []
    seen_urls: set[str] = set()

    def add(new: list[Source]) -> None:
        for src in new:
            if src.url not in seen_urls:
                seen_urls.add(src.url)
                sources.append(src)

    for i, variant in enumerate(query_variants(query)):
        if i > 0 and len(sources) >= 3:
            break
        try:
            add(wikipedia_search(variant, wiki_limit))
        except Exception:
            pass
        if len(sources) < 3:
            add(duckduckgo_search(variant, ddg_limit))
    return sources
