#!/usr/bin/env python3
import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlparse

import requests
import urllib3

__version__ = "2.0.0"

USE_COLOR = sys.stderr.isatty() and not os.environ.get("NO_COLOR")
QUIET = False
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def paint(code):
    return f"\033[{code}m" if USE_COLOR else ""


BOLD, DIM, RED, GREEN, YELLOW, CYAN, MAGENTA, RESET = (
    paint(c) for c in ("1", "2", "31", "32", "33", "36", "35", "0")
)


def banner():
    print(
        f"\n  {BOLD}robotScraper{RESET} {DIM}v{__version__}{RESET}\n"
        f"  {DIM}robots.txt paths to live urls · github.com/robotshell{RESET}\n",
        file=sys.stderr,
    )


def log(tag, color, msg):
    if not QUIET:
        print(f"{color}[{tag}]{RESET} {msg}", file=sys.stderr)


def info(msg):
    log("*", CYAN, msg)


def good(msg):
    log("+", GREEN, msg)


def warn(msg):
    log("!", YELLOW, msg)


def fail(msg):
    print(f"{RED}[x]{RESET} {msg}", file=sys.stderr)
    sys.exit(1)


def status_color(code):
    if code < 300:
        return GREEN
    if code < 400:
        return CYAN
    if code in (401, 403):
        return MAGENTA
    if code < 500:
        return DIM
    return RED


def parse_codes(value):
    codes = set()
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo, hi = part.split("-", 1)
            codes.update(range(int(lo), int(hi) + 1))
        else:
            codes.add(int(part))
    return codes


def normalize(target):
    target = target.strip().rstrip("/")
    if not target.startswith(("http://", "https://")):
        target = "https://" + target
    return target


def parse_robots(text):
    rules = {}
    sitemaps = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key, value = key.strip().lower(), value.strip()
        if key == "sitemap" and value:
            sitemaps.append(value)
        elif key in ("allow", "disallow") and value.startswith("/"):
            rules.setdefault(value, key)
    return rules, sitemaps


def to_path(rule):
    path = rule.rstrip("$")
    while path.endswith("*"):
        path = path[:-1]
    if "*" in path or not path or path == "/":
        return None
    return path


class Scanner:
    def __init__(self, opts):
        self.opts = opts
        self.session = requests.Session()
        self.session.headers["User-Agent"] = opts.user_agent
        for h in opts.header or []:
            if ":" in h:
                k, v = h.split(":", 1)
                self.session.headers[k.strip()] = v.strip()
        self.session.verify = not opts.insecure
        if opts.proxy:
            self.session.proxies = {"http": opts.proxy, "https": opts.proxy}

    def get(self, url, **kwargs):
        try:
            return self.session.get(url, timeout=self.opts.timeout, **kwargs)
        except requests.RequestException:
            return None

    def fetch_robots(self, base):
        candidates = [base]
        if base.startswith("https://") and not self.opts.no_fallback:
            candidates.append("http://" + base[8:])
        for candidate in candidates:
            r = self.get(candidate + "/robots.txt")
            if r is None:
                continue
            body = r.text
            if r.status_code == 200 and "<html" not in body[:500].lower():
                final = r.url.rsplit("/robots.txt", 1)[0]
                return final, body
        return base, None

    def wayback(self, base):
        host = urlparse(base).netloc
        r = self.get(
            "https://web.archive.org/cdx/search/cdx",
            params={
                "url": f"{host}/robots.txt",
                "output": "json",
                "fl": "timestamp,original",
                "filter": "statuscode:200",
                "collapse": "digest",
            },
        )
        if r is None or r.status_code != 200:
            warn("wayback machine didn't answer")
            return []
        try:
            rows = r.json()[1:]
        except ValueError:
            return []
        rows = rows[-self.opts.wayback_limit:]
        bodies = []
        for ts, original in rows:
            snap = self.get(f"https://web.archive.org/web/{ts}id_/{original}")
            if snap is not None and snap.status_code == 200:
                bodies.append(snap.text)
        return bodies

    def probe(self, url):
        r = self.get(url, allow_redirects=False)
        if r is None:
            return None
        return {
            "url": url,
            "status": r.status_code,
            "length": len(r.content),
            "location": r.headers.get("Location", ""),
        }


def show(result):
    code = result["status"]
    line = f"{status_color(code)}[{code}]{RESET} {result['url']} {DIM}{result['length']}b{RESET}"
    if result["location"]:
        line += f" {DIM}->{RESET} {result['location']}"
    if QUIET:
        print(result["url"], flush=True)
    else:
        print(line, flush=True)


def scan(target, scanner, opts):
    base, body = scanner.fetch_robots(normalize(target))
    info(f"{BOLD}{base}{RESET}")
    texts = [body] if body else []
    if body:
        good("robots.txt found")
    else:
        warn("no robots.txt")

    if opts.wayback:
        old = scanner.wayback(base)
        if old:
            good(f"{len(old)} archived versions from the wayback machine")
        texts += old

    rules, sitemaps = {}, []
    for text in texts:
        r, s = parse_robots(text)
        for path, kind in r.items():
            rules.setdefault(path, kind)
        sitemaps += [x for x in s if x not in sitemaps]

    if not rules:
        if texts:
            warn("no allow or disallow rules")
        return {"target": base, "robots": bool(body), "sitemaps": sitemaps, "patterns": [], "results": []}

    paths, patterns = [], []
    for rule in rules:
        path = to_path(rule)
        if path:
            paths.append(path)
        elif rule != "/":
            patterns.append(rule)
    paths = sorted(set(paths))

    allowed = sum(1 for k in rules.values() if k == "allow")
    info(f"{len(rules)} rules ({allowed} allow, {len(rules) - allowed} disallow), probing {len(paths)} paths")
    for s in sitemaps:
        log("~", DIM, f"sitemap {s}")

    results = []
    urls = [urljoin(base + "/", p.lstrip("/")) for p in paths]
    with ThreadPoolExecutor(max_workers=opts.threads) as pool:
        for result in pool.map(scanner.probe, urls):
            if result is None:
                continue
            if opts.match and result["status"] not in opts.match:
                continue
            if opts.filter and result["status"] in opts.filter:
                continue
            results.append(result)
            show(result)

    if patterns and not QUIET:
        log("~", DIM, f"{len(patterns)} wildcard rules not probed: {' '.join(patterns[:5])}{' ...' if len(patterns) > 5 else ''}")

    return {"target": base, "robots": bool(body), "sitemaps": sitemaps, "patterns": patterns, "results": results}


def load_targets(opts):
    targets = list(opts.domain or [])
    if opts.list:
        try:
            with open(opts.list, encoding="utf-8") as fh:
                targets += [l.strip() for l in fh if l.strip() and not l.startswith("#")]
        except OSError as e:
            fail(f"can't read {opts.list}: {e.strerror}")
    if not targets and not sys.stdin.isatty():
        targets += [l.strip() for l in sys.stdin if l.strip()]
    return list(dict.fromkeys(targets))


def parse_args():
    p = argparse.ArgumentParser(
        prog="robotscraper",
        usage="%(prog)s -d DOMAIN [options]",
        formatter_class=lambda prog: argparse.HelpFormatter(prog, max_help_position=30),
    )
    p.add_argument("-d", "--domain", action="append", help="domain or url, can be repeated")
    p.add_argument("-l", "--list", help="file with one domain per line")
    p.add_argument("-w", "--wayback", action="store_true", help="also pull old robots.txt versions from archive.org")
    p.add_argument("--wayback-limit", type=int, default=20, help="max archived versions per domain (default 20)")
    p.add_argument("-mc", "--match", type=parse_codes, help="only show these codes, e.g. 200,301-302")
    p.add_argument("-fc", "--filter", type=parse_codes, help="hide these codes, e.g. 404")
    p.add_argument("-t", "--threads", type=int, default=10, help="concurrent requests (default 10)")
    p.add_argument("-H", "--header", action="append", help="extra header, can be repeated")
    p.add_argument("-ua", "--user-agent", default=UA, help="custom user agent")
    p.add_argument("-p", "--proxy", help="http or socks5 proxy")
    p.add_argument("-k", "--insecure", action="store_true", help="skip tls verification")
    p.add_argument("--no-fallback", action="store_true", help="don't retry over http")
    p.add_argument("--timeout", type=int, default=10, help="request timeout (default 10)")
    p.add_argument("-o", "-s", "--output", dest="output", help="save results to file")
    p.add_argument("--json", action="store_true", help="save output as json")
    p.add_argument("-q", "--quiet", action="store_true", help="print only urls")
    p.add_argument("-v", "--version", action="version", version=f"robotScraper {__version__}")
    return p, p.parse_args()


def save(report, opts):
    try:
        with open(opts.output, "w", encoding="utf-8") as fh:
            if opts.json:
                json.dump(report, fh, indent=2, ensure_ascii=False)
            else:
                for entry in report:
                    for r in entry["results"]:
                        fh.write(f"{r['status']} {r['url']}\n")
    except OSError as e:
        fail(f"can't write {opts.output}: {e.strerror}")


def main():
    global QUIET
    parser, opts = parse_args()
    QUIET = opts.quiet

    if not QUIET:
        banner()

    targets = load_targets(opts)
    if not targets:
        parser.print_usage(sys.stderr)
        fail("no domain given, use -d, -l or pipe them through stdin")

    if opts.insecure:
        urllib3.disable_warnings()

    scanner = Scanner(opts)
    report = []

    try:
        for target in targets:
            report.append(scan(target, scanner, opts))
            if not QUIET:
                print(file=sys.stderr)
    except KeyboardInterrupt:
        warn("interrupted")

    if opts.output:
        save(report, opts)
        good(f"results saved to {opts.output}")


if __name__ == "__main__":
    main()
