from __future__ import annotations

import argparse
import os
import sys

from .core import approved_domains, connect, fetch_page, is_approved, retrieve, save_page, search_web


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="weblearner", description="Collect public web pages and ask questions over your local knowledge base.")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("search", help="search the web for candidate pages")
    s.add_argument("query", nargs="+")
    s.add_argument("--mode", choices=("open", "approved"), default="open")
    s = sub.add_parser("add", help="fetch, extract, and save a public HTML page")
    s.add_argument("url")
    s.add_argument("--mode", choices=("open", "approved"), default="open")
    s = sub.add_parser("approve-domain", help="add a domain to the approved-source list")
    s.add_argument("domain", help="domain name, such as docs.python.org")
    s = sub.add_parser("approved-domains", help="list approved-source domains")
    s = sub.add_parser("ask", help="retrieve source passages related to a question")
    s.add_argument("question", nargs="+")
    s = sub.add_parser("sources", help="list saved sources")
    s.add_argument("--limit", type=int, default=30)
    return p


def main() -> int:
    args = parser().parse_args()
    db_path = os.environ.get("WEBLEARNER_DB")
    db = connect(db_path)
    try:
        if args.command == "search":
            query = " ".join(args.query)
            domains = approved_domains(db)
            if args.mode == "approved":
                if not domains:
                    raise ValueError("No approved domains yet. Add one with approve-domain first.")
                query += " " + " OR ".join(f"site:{domain}" for domain in domains)
            results = search_web(query)
            if args.mode == "approved":
                results = [row for row in results if is_approved(row[1], domains)]
            if not results:
                print("No results found. The search page may have changed or blocked this request.")
            for index, (title, url, snippet) in enumerate(results, 1):
                print(f"{index}. {title}\n   {url}\n   {snippet}\n")
        elif args.command == "add":
            page = fetch_page(args.url)
            if args.mode == "approved" and not is_approved(page.url, approved_domains(db)):
                raise ValueError("This URL is outside your approved domains. Use open mode or approve its domain.")
            source_id, _ = save_page(page, db, args.mode)
            row = db.execute("SELECT essence FROM sources WHERE id=?", (source_id,)).fetchone()
            print(f"Saved #{source_id}: {page.title}\n{page.url}\n\nExtracted essence:\n{row[0]}")
        elif args.command == "approve-domain":
            domain = args.domain.lower().strip().rstrip(".")
            if not domain or "." not in domain or ":" in domain or "/" in domain:
                raise ValueError("Enter a hostname such as docs.python.org, without a scheme or path.")
            db.execute("INSERT OR IGNORE INTO approved_domains(domain) VALUES(?)", (domain,))
            db.commit()
            print(f"Approved {domain} and its subdomains.")
        elif args.command == "approved-domains":
            domains = approved_domains(db)
            print("\n".join(domains) if domains else "No approved domains yet.")
        elif args.command == "ask":
            question = " ".join(args.question)
            hits = retrieve(question, db)
            if not hits:
                print("I couldn't find a relevant saved source. Search and add a page first.")
                return 0
            print("Answer from saved sources (extractive baseline; verify against the cited pages):\n")
            for index, (source_id, title, url, essence, score) in enumerate(hits, 1):
                print(f"[{index}] {title}\n{essence}\nSource: {url}\n")
        elif args.command == "sources":
            rows = db.execute("SELECT id,title,url,fetched_at,source_mode FROM sources ORDER BY fetched_at DESC LIMIT ?", (args.limit,)).fetchall()
            if not rows:
                print("No saved sources yet.")
            for source_id, title, url, fetched_at, mode in rows:
                print(f"#{source_id}  {title}\n    {url}  ({fetched_at}; {mode} mode)")
    except (ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    finally:
        db.close()
    return 0

