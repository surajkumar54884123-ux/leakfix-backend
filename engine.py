import requests, ssl, socket
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse

url = input("URL: ").strip()
if not url.startswith("http"): url = "https://" + url
host = urlparse(url).netloc
score = 100

print("\n=== LeakFix AI — Final Engine v4 ===")
print("URL:", url)

try:
    r = requests.get(url, timeout=15, headers={"User-Agent":"Mozilla/5.0"})
    soup = BeautifulSoup(r.text, "html.parser")

    print("\n--- Basic ---")
    print("Status:", r.status_code)
    t = soup.title.string.strip() if soup.title and soup.title.string else ""
    print("Title:", t if t else "MISSING")
    if not t: score -= 10
    d = soup.find("meta", attrs={"name":"description"})
    desc = d["content"] if d and d.get("content") else ""
    print("Meta description:", desc if desc else "MISSING")
    if not desc: score -= 10
    kw = soup.find("meta", attrs={"name":"keywords"})
    print("Meta keywords:", kw["content"] if kw and kw.get("content") else "MISSING")

    print("\n--- Structure ---")
    h1 = soup.find_all("h1"); h2 = soup.find_all("h2"); h3 = soup.find_all("h3")
    print("Headings — H1:", len(h1), "H2:", len(h2), "H3:", len(h3))
    if len(h1) != 1: score -= 5
    vp = soup.find("meta", attrs={"name":"viewport"})
    print("Viewport meta:", "OK" if vp else "MISSING")
    if not vp: score -= 8
    can = soup.find("link", rel="canonical")
    print("Canonical:", can["href"] if can and can.get("href") else "MISSING")
    if not can: score -= 5
    html_tag = soup.find("html")
    print("Language:", html_tag.get("lang") if html_tag and html_tag.get("lang") else "MISSING")
    hl = soup.find_all("link", rel="alternate", hreflang=True)
    print("hreflang tags:", len(hl))

    print("\n--- Social / Meta ---")
    print("og:title:", "OK" if soup.find("meta", property="og:title") else "MISSING")
    print("og:description:", "OK" if soup.find("meta", property="og:description") else "MISSING")
    print("og:image:", "OK" if soup.find("meta", property="og:image") else "MISSING")
    print("twitter:card:", "OK" if soup.find("meta", attrs={"name":"twitter:card"}) else "MISSING")
    rob = soup.find("meta", attrs={"name":"robots"})
    print("meta robots:", rob["content"] if rob and rob.get("content") else "MISSING")
    print("Schema.org blocks:", len(soup.find_all("script", type="application/ld+json")))

    print("\n--- Images ---")
    imgs = soup.find_all("img")
    noalt = [i for i in imgs if not i.get("alt")]
    print("Images:", len(imgs), "| Missing alt:", len(noalt))
    if noalt: score -= min(10, len(noalt)*2)
    big = 0
    for i in imgs[:10]:
        src = i.get("src","")
        if not src: continue
        try:
            h = requests.head(urljoin(url, src), timeout=5, allow_redirects=True, headers={"User-Agent":"Mozilla/5.0"})
            cl = h.headers.get("Content-Length")
            if cl and int(cl) > 200000: big += 1
        except Exception: pass
    print("Big images (>200KB in first 10):", big)
    if big: score -= min(8, big*2)

    print("\n--- Assets ---")
    js = soup.find_all("script", src=True)
    css = soup.find_all("link", rel="stylesheet")
    print("External JS:", len(js), "| CSS files:", len(css))

    print("\n--- Mixed Content ---")
    mixed = 0
    for tag in soup.find_all(src=True) + soup.find_all(href=True):
        v = tag.get("src") or tag.get("href")
        if v and v.startswith("http://"): mixed += 1
    print("HTTP resources on page:", mixed)

    print("\n--- Links ---")
    links = soup.find_all("a", href=True)
    internal = [a for a in links if a["href"].startswith("/") or host in a["href"]]
    external = [a for a in links if a["href"].startswith("http") and host not in a["href"]]
    print("Total:", len(links), "Internal:", len(internal), "External:", len(external))
    broken = 0; checked = 0
    for a in links[:20]:
        href = a["href"].strip()
        if href.startswith("#") or href.startswith("mailto:") or href.startswith("tel:"): continue
        full = urljoin(url, href)
        checked += 1
        try:
            hr = requests.head(full, timeout=8, allow_redirects=True, headers={"User-Agent":"Mozilla/5.0"})
            if hr.status_code >= 400:
                broken += 1
                print("  Broken:", full, hr.status_code)
        except Exception:
            broken += 1
            print("  Broken (unreachable):", full)
    print("Checked:", checked, "| Broken:", broken)
    if broken: score -= min(20, broken*3)

    print("\n--- Security / Files ---")
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, 443), timeout=8) as s:
            with ctx.wrap_socket(s, server_hostname=host):
                print("HTTPS/SSL: OK")
    except Exception:
        print("HTTPS/SSL: Failed")
        score -= 15
    rp = requests.get(urljoin(url, "/robots.txt"), timeout=8, allow_redirects=True)
    print("robots.txt:", "Found" if rp.status_code == 200 else "Missing")
    sp = requests.get(urljoin(url, "/sitemap.xml"), timeout=8, allow_redirects=True)
    print("sitemap.xml:", "Found" if sp.status_code == 200 else "Missing")

    print("\n--- Redirect Chain ---")
    hops = 0; cur = url
    while hops < 5:
        try:
            h = requests.head(cur, timeout=10, allow_redirects=False, headers={"User-Agent":"Mozilla/5.0"})
            if h.status_code in (301,302,303,307,308) and h.headers.get("Location"):
                hops += 1
                cur = h.headers["Location"]
                print("  ->", cur)
            else:
                break
        except Exception: break
    print("Total redirects:", hops)

    print("\n--- Security Headers ---")
    sec = ["X-Frame-Options","Content-Security-Policy","X-Content-Type-Options","Strict-Transport-Security","Referrer-Policy"]
    for s in sec:
        print(s + ":", "OK" if r.headers.get(s) else "MISSING")

    print("\n--- Caching ---")
    print("Cache-Control:", r.headers.get("Cache-Control","MISSING"))
    print("ETag:", r.headers.get("ETag","MISSING"))
    print("Last-Modified:", r.headers.get("Last-Modified","MISSING"))

    print("\n--- Protocol ---")
    print("Server:", r.headers.get("Server","UNKNOWN"))

    score = max(0, score)
    print("\nWebsite Health Score:", score, "/ 100")
    print("(v4 — final basic engine)")

except Exception as e:
    print("Error:", e)