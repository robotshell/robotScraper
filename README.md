<h1 align="center">
  <br>
  <a href="https://github.com/robotshell/robotScraper"><img src="https://i.ibb.co/41MDdWD/robotscraper.png" alt="robotScraper" style="width:100%"></a>
</h1>

# robotScraper

**robotScraper** is a robots.txt recon tool built for Bug Bounty hunters and penetration testers.

It pulls the robots.txt of one or many targets, extracts every Allow and Disallow rule, probes each path and tells you which ones are actually alive, redirecting or forbidden.

robotScraper focuses on **paths that respond**, not on dumping a text file you could read in the browser

---

## 🚀 Features

- Single target, multiple targets from file or stdin
- Allow, Disallow and Sitemap extraction with comment handling
- Concurrent probing of every path (--threads)
- Status code, response size and redirect location for each path
- Historical robots.txt versions from the Wayback Machine (--wayback)
- Wildcard rules (*, $) reported separately instead of probed blindly
- Status code matching and filtering (-mc, -fc)
- Automatic HTTPS to HTTP fallback
- Custom headers, user agent and proxy support
- TLS verification bypass for internal or lab targets (-k)
- Plain text or JSON export
- Quiet mode with clean stdout for piping into other tools

---

## 🧠 Why robots.txt?

robots.txt tells search engines which parts of a site they should not index, and that is often exactly the list of places an attacker wants to look at.

Admin panels, backups, staging folders, internal APIs and old endpoints end up there because someone wanted to hide them from Google, not because they were protected.

Old versions are even more interesting: paths removed from the current file are frequently still deployed and forgotten.

robotScraper detects:

- Hidden paths that return 200

- Forbidden paths (401/403) worth testing for access control bypasses

- Redirects that reveal login portals or internal hosts

- Paths that only appeared in archived versions of the file
---

## 📦 Installation

```bash
git clone https://github.com/robotshell/robotScraper.git
cd robotScraper
pip install -r requirements.txt
```

Python 3.9 or newer is required.

## ⚙️ Usage
Scan a single target
```bash
python3 robotscraper.py -d target.com
```

Scan multiple targets
```bash
python3 robotscraper.py -l targets.txt
```

Include archived versions from the Wayback Machine
```bash
python3 robotscraper.py -d target.com --wayback
```
- --wayback → Downloads every unique robots.txt snapshot stored in archive.org

- Rules from all versions are merged and deduplicated before probing

- --wayback-limit controls how many snapshots are fetched (default 20, newest first)

Only show interesting responses
```bash
python3 robotscraper.py -l targets.txt -mc 200,401,403
```

Go through Burp with a session cookie
```bash
python3 robotscraper.py -d target.com -p http://127.0.0.1:8080 -k -H "Cookie: session=xxxx"
```

JSON output
```bash
python3 robotscraper.py -d target.com --wayback -o report.json --json
```

Pipe into other tools
```bash
cat targets.txt | python3 robotscraper.py -q -mc 200 | nuclei -silent
```

## 🛠️ Options
```
-d, --domain DOMAIN       domain or url, can be repeated
-l, --list LIST           file with one domain per line
-w, --wayback             also pull old robots.txt versions from archive.org
--wayback-limit N         max archived versions per domain (default 20)
-mc, --match CODES        only show these codes, e.g. 200,301-302
-fc, --filter CODES       hide these codes, e.g. 404
-t, --threads N           concurrent requests (default 10)
-H, --header HEADER       extra header, can be repeated
-ua, --user-agent UA      custom user agent
-p, --proxy PROXY         http or socks5 proxy
-k, --insecure            skip tls verification
--no-fallback             don't retry over http
--timeout N               request timeout (default 10)
-o, -s, --output FILE     save results to file
--json                    save output as json
-q, --quiet               print only urls
-v, --version             show version
```

## 🔍 Example Output
```bash
  robotScraper v2.0.0
  robots.txt paths to live urls · github.com/robotshell

[*] https://target.com
[+] robots.txt found
[+] 6 archived versions from the wayback machine
[*] 14 rules (2 allow, 12 disallow), probing 12 paths
[~] sitemap https://target.com/sitemap.xml
[200] https://target.com/backup/ 2048b
[403] https://target.com/admin/ 162b
[302] https://target.com/staging/ 0b -> https://sso.target.com/login
[404] https://target.com/old-api/ 1245b
[~] 2 wildcard rules not probed: /*.bak$ /*?sessionid=
```

If the target has no robots.txt:

```
[!] no robots.txt
```

## 📐 Probe Logic
A path is probed when:

- It comes from an Allow or Disallow rule in the current or an archived robots.txt

- It is a concrete path, not the root and not a wildcard pattern

- Trailing * and $ are stripped first, so /admin/* becomes /admin/

robotScraper does NOT:

- Follow redirects, so you see where each path really points

- Treat HTML error pages served as robots.txt as valid files

- Probe the same path twice

- Mix logs with results on stdout

## 📜 License
MIT License

## 🛡️ Responsible Usage

This tool is intended for:
- Authorized security testing.
- Bug bounty programs within scope.
- Research environments.

Important: Do not access or exploit restricted paths found with this tool without authorization. Always follow responsible disclosure policies.
