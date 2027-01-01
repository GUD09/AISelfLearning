from __future__ import annotations

import html
import ipaddress
import json
import re
import socket
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from urllib.request import HTTPRedirectHandler, build_opener
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

USER_AGENT = "WebLearningPrototype/0.1 (personal research tool)"
MAX_BYTES = 2_000_000
TIMEOUT = 12
STOPWORDS = {
    "about", "after", "again", "also", "and", "are", "because", "been", "before", "being", "between", "but",
    "can", "could", "did", "does", "from", "have", "how", "into", "its", "more", "most", "only", "other",
    "our", "out", "should", "some", "such", "than", "that", "their", "them", "then", "there", "these",
    "they", "this", "those", "through", "under", "using", "was", "were", "what", "when", "where", "which",
    "while", "will", "with", "would", "you", "your", "the", "for", "are", "not", "all", "any", "has", "had",
    "a", "an", "as", "at", "be", "by", "do", "in", "is", "it", "of", "on", "or", "to",
}


@dataclass
class Page:
    url: str
    title: str
    text: str


class TextExtractor(HTMLParser):
    """Extract title and readable text while ignoring scripts and page chrome."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.parts: list[str] = []
        self._in_title = False
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "pre", "dl", "h1", "h2", "h3", "h4", "h5", "h6"}:
            self._skip_depth += 1
        elif tag == "title":
            self._in_title = True
        elif tag in {"p", "h1", "h2", "h3", "li", "blockquote", "article", "section", "div", "dl", "dt", "dd", "ul", "ol", "table", "tr", "td", "th", "br"} and not self._skip_depth:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "pre", "dl", "h1", "h2", "h3", "h4", "h5", "h6"} and self._skip_depth:
            self._skip_depth -= 1
        if tag == "title":
            self._in_title = False
        if tag in {"p", "h1", "h2", "h3", "li", "blockquote", "article", "section", "div", "dl", "dt", "dd", "ul", "ol", "table", "tr", "td", "th"} and not self._skip_depth:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        if not self._skip_depth:
            clean = " ".join(data.split())
            if clean:
                self.parts.append(clean)


class SearchResultsParser(HTMLParser):
    """Read DuckDuckGo result anchors and snippets independent of attribute order."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self.snippets: list[str] = []
        self._link_url: str | None = None
        self._link_text: list[str] = []
        self._snippet_tag: str | None = None
        self._snippet_stack: list[str] = []
        self._snippet_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        classes = set((values.get("class") or "").split())
        if tag == "a" and classes.intersection({"result__a", "result-link"}):
            self._link_url = values.get("href") or ""
            self._link_text = []
        if self._snippet_tag is None and classes.intersection({"result__snippet", "result-snippet"}):
            self._snippet_tag = tag
            self._snippet_stack = [tag]
            self._snippet_text = []
        elif self._snippet_tag is not None:
            if tag not in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}:
                self._snippet_stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._link_url is not None:
            self.links.append((self._link_url, " ".join(" ".join(self._link_text).split())))
            self._link_url = None
            self._link_text = []
        if self._snippet_tag is not None:
            if tag in self._snippet_stack:
                del self._snippet_stack[len(self._snippet_stack) - 1 - self._snippet_stack[::-1].index(tag):]
            if not self._snippet_stack:
                self.snippets.append(" ".join(" ".join(self._snippet_text).split()))
                self._snippet_tag = None
                self._snippet_text = []

    def handle_data(self, data: str) -> None:
        if self._link_url is not None:
            self._link_text.append(data)
        if self._snippet_tag is not None:
            self._snippet_text.append(data)


class PublicRedirectHandler(HTTPRedirectHandler):
    """Reject redirects to local or private hosts before following them."""

    def __init__(self, allowed_domains: list[str] | None = None):
        super().__init__()
        self.allowed_domains = allowed_domains

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_public_url(newurl)
        if self.allowed_domains is not None and not is_approved(newurl, self.allowed_domains):
            raise ValueError("A redirect left the approved-domain list.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _validate_public_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Use a complete public http:// or https:// URL.")
    host = parsed.hostname.lower().rstrip(".")
    if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        raise ValueError("Local and private network URLs are not allowed.")
    try:
        addresses = {ipaddress.ip_address(host)}
    except ValueError:
        try:
            addresses = {ipaddress.ip_address(info[4][0]) for info in socket.getaddrinfo(host, None)}
        except OSError as exc:
            raise ValueError(f"Could not resolve host: {host}") from exc
    if not addresses or any(not addr.is_global for addr in addresses):
        raise ValueError("Local and private network URLs are not allowed.")
    return urllib.parse.urlunparse(parsed._replace(fragment=""))


def fetch_page(url: str, allowed_domains: list[str] | None = None) -> Page:
    safe_url = _validate_public_url(url)
    if allowed_domains is not None and not is_approved(safe_url, allowed_domains):
        raise ValueError("This URL is outside your approved domains.")
    request = urllib.request.Request(safe_url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    try:
        with build_opener(PublicRedirectHandler(allowed_domains)).open(request, timeout=TIMEOUT) as response:
            content_type = response.headers.get_content_type()
            if content_type not in {"text/html", "application/xhtml+xml"}:
                raise ValueError(f"Expected an HTML page, got {content_type}.")
            body = response.read(MAX_BYTES + 1)
            final_url = _validate_public_url(response.geturl())
            if allowed_domains is not None and not is_approved(final_url, allowed_domains):
                raise ValueError("The final page URL is outside your approved domains.")
            charset = response.headers.get_content_charset() or "utf-8"
    except urllib.error.URLError as exc:
        raise ValueError(f"Could not fetch page: {exc.reason}") from exc
    if len(body) > MAX_BYTES:
        raise ValueError("Page is larger than the 2 MB download limit.")
    parser = TextExtractor()
    parser.feed(body.decode(charset, errors="replace"))
    text = re.sub(r"[ \t]+", " ", "\n".join(parser.parts))
    text = re.sub(r"\n{3,}", "\n\n", html.unescape(text)).strip()
    if len(text) < 80:
        raise ValueError("The page did not contain enough readable text. It may require JavaScript.")
    title = " ".join(" ".join(parser.title_parts).split()) or urllib.parse.urlparse(final_url).netloc
    return Page(final_url, title[:300], text[:500_000])


def search_web(query: str, limit: int = 8) -> list[tuple[str, str, str]]:
    params = urllib.parse.urlencode({"q": query})
    request = urllib.request.Request(
        "https://lite.duckduckgo.com/lite/?" + params,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
    )
    try:
        with build_opener(PublicRedirectHandler()).open(request, timeout=TIMEOUT) as response:
            body = response.read(MAX_BYTES).decode("utf-8", errors="replace")
            if response.status == 202:
                raise ValueError("The search provider returned an automated-access challenge. Try again later.")
    except urllib.error.URLError as exc:
        raise ValueError(f"Search request failed: {exc.reason}") from exc
    parser = SearchResultsParser()
    parser.feed(body)
    results: list[tuple[str, str, str]] = []
    for index, (href, title) in enumerate(parser.links):
        url = html.unescape(href)
        snippet = parser.snippets[index] if index < len(parser.snippets) else ""
        url = urllib.parse.unquote(url)
        if "uddg=" in url:
            query_part = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            url = query_part.get("uddg", [url])[0]
        if url.startswith("//"):
            url = "https:" + url
        try:
            url = _validate_public_url(url)
        except ValueError:
            continue
        results.append((" ".join(html.unescape(title).split()), url, " ".join(html.unescape(snippet).split())))
        if len(results) >= limit:
            break
    return results


def _terms(text: str) -> set[str]:
    return {word.lower() for word in re.findall(r"[A-Za-z0-9][A-Za-z0-9'-]{1,}", text) if word.lower() not in STOPWORDS}


def extract_essence(text: str, max_sentences: int = 5) -> str:
    normalized = re.sub(r"\s+", " ", text).strip()
    sentences = [" ".join(s.split()) for s in re.split(r"(?<=[.!?])\s+", normalized) if len(s.strip()) > 45]
    if not sentences:
        return text[:900]
    frequencies: dict[str, int] = {}
    for word in _terms(text):
        frequencies[word] = len(re.findall(rf"\b{re.escape(word)}\b", text, re.I))
    ranked = []
    for index, sentence in enumerate(sentences):
        words = _terms(sentence)
        score = sum(frequencies.get(word, 0) for word in words) / max(1, len(words))
        if index == 0:
            score *= 1.12
        ranked.append((score, index, sentence))
    selected = sorted(ranked, reverse=True)[:max_sentences]
    return " ".join(sentence for _, _, sentence in sorted(selected, key=lambda row: row[1]))


def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    if db_path is None:
        db_path = Path(__file__).resolve().parent.parent / "data" / "knowledge.sqlite3"
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""CREATE TABLE IF NOT EXISTS sources (
        id INTEGER PRIMARY KEY, url TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
        fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, body TEXT NOT NULL, essence TEXT NOT NULL
    )""")
    db.execute("CREATE TABLE IF NOT EXISTS approved_domains (domain TEXT PRIMARY KEY)")
    db.execute("""CREATE TABLE IF NOT EXISTS feedback (
        id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES sources(id),
        usefulness INTEGER NOT NULL CHECK(usefulness BETWEEN 1 AND 5),
        note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    columns = {row[1] for row in db.execute("PRAGMA table_info(sources)")}
    if "source_mode" not in columns:
        db.execute("ALTER TABLE sources ADD COLUMN source_mode TEXT NOT NULL DEFAULT 'open'")
    db.commit()
    return db


def approved_domains(db: sqlite3.Connection) -> list[str]:
    return [row[0] for row in db.execute("SELECT domain FROM approved_domains ORDER BY domain")]


def is_approved(url: str, domains: list[str]) -> bool:
    host = urllib.parse.urlparse(url).hostname or ""
    return any(host == domain or host.endswith("." + domain) for domain in domains)


def save_page(page: Page, db: sqlite3.Connection, source_mode: str = "open") -> tuple[int, bool]:
    essence = extract_essence(page.text)
    cur = db.execute(
        "INSERT INTO sources(url,title,body,essence,source_mode) VALUES(?,?,?,?,?) "
        "ON CONFLICT(url) DO UPDATE SET title=excluded.title, fetched_at=CURRENT_TIMESTAMP, body=excluded.body, essence=excluded.essence, source_mode=excluded.source_mode",
        (page.url, page.title, page.text, essence, source_mode),
    )
    db.commit()
    row = db.execute("SELECT id FROM sources WHERE url=?", (page.url,)).fetchone()
    return int(row[0]), cur.rowcount == 1


def retrieve(question: str, db: sqlite3.Connection, limit: int = 5) -> list[tuple[int, str, str, str, float]]:
    qterms = _terms(question)
    rows = db.execute("""SELECT s.id,s.title,s.url,s.body,
        COALESCE(AVG(f.usefulness),3.0),COUNT(f.id)
        FROM sources s LEFT JOIN feedback f ON f.source_id=s.id
        GROUP BY s.id,s.title,s.url,s.body""").fetchall()
    ranked = []
    for source_id, title, url, body, average_usefulness, rating_count in rows:
        terms = _terms(title + " " + body)
        overlap = len(qterms & terms)
        if overlap:
            relevance = overlap / max(1, len(qterms)) + 0.15 * overlap / max(1, len(terms) ** 0.5)
            # Small, confidence-weighted preference from saved ratings; never overrides text relevance.
            confidence = min(1.0, rating_count / 3.0)
            feedback_adjustment = 0.2 * ((average_usefulness - 3.0) / 2.0) * confidence
            score = relevance + feedback_adjustment
            ranked.append((source_id, title, url, extract_relevant_passages(body, question), score))
    return sorted(ranked, key=lambda row: row[4], reverse=True)[:limit]


def extract_relevant_passages(text: str, question: str, max_sentences: int = 2) -> str:
    """Return the most question-relevant complete sentences from a saved page."""
    qterms = _terms(question)
    normalized = re.sub(r"\s+", " ", text).strip()
    sentences = [sentence.strip() for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", normalized)]
    ranked: list[tuple[float, int, str]] = []
    for index, sentence in enumerate(sentences):
        words = _terms(sentence)
        matches = len(qterms & words)
        looks_like_section_number = len(words) < 15 and re.search(r"\b\d+(?:\.\d+)+\.?$", sentence)
        if matches and len(sentence) >= 35 and not sentence.rstrip().endswith(":") and not looks_like_section_number:
            relevance = matches / max(1, len(qterms)) + 0.1 * matches / max(1, len(words) ** 0.5)
            ranked.append((relevance, index, sentence))
    if not ranked:
        return extract_essence(text)
    selected = sorted(ranked, key=lambda row: (-row[0], row[1]))[:max_sentences]
    return " ".join(sentence for _, _, sentence in sorted(selected, key=lambda row: row[1]))


def record_feedback(source_id: int, usefulness: int, note: str, db: sqlite3.Connection) -> None:
    exists = db.execute("SELECT 1 FROM sources WHERE id=?", (source_id,)).fetchone()
    if not exists:
        raise ValueError(f"No saved source has ID {source_id}.")
    if usefulness < 1 or usefulness > 5:
        raise ValueError("Usefulness must be a whole number from 1 to 5.")
    db.execute("INSERT INTO feedback(source_id,usefulness,note) VALUES(?,?,?)", (source_id, usefulness, note))
    db.commit()


def remove_source(source_id: int, db: sqlite3.Connection) -> None:
    exists = db.execute("SELECT 1 FROM sources WHERE id=?", (source_id,)).fetchone()
    if not exists:
        raise ValueError(f"No saved source has ID {source_id}.")
    with db:
        db.execute("DELETE FROM feedback WHERE source_id=?", (source_id,))
        db.execute("DELETE FROM sources WHERE id=?", (source_id,))


def feedback_summary(db: sqlite3.Connection) -> list[tuple[int, str, int, float, int]]:
    return db.execute("""SELECT s.id,s.title,COUNT(f.id),ROUND(AVG(f.usefulness),2),MAX(f.usefulness)
        FROM sources s JOIN feedback f ON f.source_id=s.id
        GROUP BY s.id,s.title ORDER BY AVG(f.usefulness) DESC,COUNT(f.id) DESC""").fetchall()


def feedback_entries(db: sqlite3.Connection, limit: int = 30) -> list[tuple[int, str, int, str, str]]:
    return db.execute("""SELECT s.id,s.title,f.usefulness,f.note,f.created_at
        FROM feedback f JOIN sources s ON s.id=f.source_id
        ORDER BY f.created_at DESC,f.id DESC LIMIT ?""", (limit,)).fetchall()


def evaluate_retrieval(dataset_path: str | Path, db: sqlite3.Connection, k: int = 5) -> dict[str, float | int]:
    """Measure retrieval against manually labeled relevant source URLs in JSONL."""
    if k < 1:
        raise ValueError("k must be at least 1.")
    path = Path(dataset_path)
    if not path.is_file():
        raise ValueError(f"Evaluation file not found: {path}")
    evaluated = 0
    hits = 0
    reciprocal_rank_total = 0.0
    for line_number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            item = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON on evaluation line {line_number}: {exc.msg}") from exc
        query = item.get("question") if isinstance(item, dict) else None
        relevant = item.get("relevant_urls") if isinstance(item, dict) else None
        if not isinstance(query, str) or not query.strip():
            raise ValueError(f"Line {line_number} needs a non-empty question string.")
        if not isinstance(relevant, list) or not relevant or not all(isinstance(url, str) for url in relevant):
            raise ValueError(f"Line {line_number} needs a non-empty relevant_urls list.")
        relevant_set = {url.rstrip("/") for url in relevant}
        ranked = retrieve(query, db, limit=k)
        ranked_urls = [row[2].rstrip("/") for row in ranked]
        positions = [idx for idx, url in enumerate(ranked_urls, 1) if url in relevant_set]
        evaluated += 1
        if positions:
            hits += 1
            reciprocal_rank_total += 1 / positions[0]
    if evaluated == 0:
        raise ValueError(f"Evaluation file is empty: {path}")
    return {"questions": evaluated, "recall_at_k": hits / evaluated, "mrr_at_k": reciprocal_rank_total / evaluated, "k": k}

