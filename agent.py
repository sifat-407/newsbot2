"""News -> Photo card (Strip Style) -> Facebook pages. 100% free.
Notun news paile: card baniye post (caption = title), comment e link.
Prottek page e 5/6 ta card er por ekta link-share (caption e link thakbe na)."""
import os, re, io, json, sys, html, base64, random, subprocess, datetime, unicodedata
import requests, yaml, feedparser

ROOT = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(ROOT, "state.json")
CFG = yaml.safe_load(open(os.path.join(ROOT, "config.yaml"), encoding="utf-8"))
UA = {"User-Agent": "Mozilla/5.0 (compatible; NewsPoster/1.0)"}
DRY_RUN = os.getenv("DRY_RUN") == "1"
TEST_LATEST = os.getenv("TEST_LATEST") == "1"
GRAPH = "https://graph.facebook.com/v21.0"


REAL_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


class _Browser:
    """Ekta-i Chromium browser shob kaje (bot-protected site, card render)."""
    p = b = ctx = None

    def browser(self):
        if not self.b:
            from playwright.sync_api import sync_playwright
            self.p = sync_playwright().start()
            try:
                self.b = self.p.chromium.launch()
            except Exception:
                subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True)
                self.b = self.p.chromium.launch()
        return self.b

    def get(self, url):
        br = self.browser()
        if not self.ctx:
            self.ctx = br.new_context(user_agent=REAL_UA)
        pg = self.ctx.new_page()
        try:  # JS challenge pass kore cookie nite
            pg.goto(url, wait_until="networkidle", timeout=45000)
            pg.wait_for_timeout(1500)
        except Exception:
            pass
        pg.close()
        r = self.ctx.request.get(url, timeout=45000)
        return r.body(), r.headers.get("content-type", "")

    def close(self):
        if self.b:
            self.b.close()
            self.p.stop()


BR = _Browser()


def looks_blocked(body):
    head = body[:6000].lower()
    return any(k in head for k in (b"slowaes", b"aes.js", b"__test", b"captcha", b"just a moment", b"cf-chl"))


def http_get(url, referer=None):
    """Age normal request; block hole real browser diye."""
    try:
        h = {**UA, "User-Agent": REAL_UA}
        if referer:
            h["Referer"] = referer
        r = requests.get(url, headers=h, timeout=30)
        if r.status_code == 200 and not looks_blocked(r.content):
            return r.content, r.headers.get("content-type", "")
        print(f"  (normal request block/fail: {url} -> browser e try korchi)")
    except Exception as e:
        print(f"  (request error {e}; browser e try korchi)")
    return BR.get(url)


# ---------- state ----------
def load_state():
    if os.path.exists(STATE_FILE):
        return json.load(open(STATE_FILE, encoding="utf-8"))
    return {"seen": [], "pages": {}}


def save_state(st):
    st["seen"] = st["seen"][-500:]
    json.dump(st, open(STATE_FILE, "w", encoding="utf-8"), indent=2, ensure_ascii=False)


# ---------- news ----------
def og_image(page_html):
    for pat in (r'<meta[^>]+property=["\']og:image["\'][^>]*content=["\']([^"\']+)',
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]*property=["\']og:image["\']'):
        m = re.search(pat, page_html)
        if m:
            return html.unescape(m.group(1))
    return None


def feed_image(e):
    for key in ("media_content", "media_thumbnail"):
        if e.get(key):
            return e[key][0].get("url")
    for l in e.get("links", []):
        if l.get("rel") == "enclosure" and "image" in l.get("type", ""):
            return l.get("href")
    return None


def fetch_news():
    body, _ = http_get(CFG["news"]["feed_url"])
    feed = feedparser.parse(body)
    items = [dict(title=html.unescape(e.title).strip(), link=e.link, image=feed_image(e)) for e in feed.entries]
    if not items:
        sys.exit("Feed e kono news paoa jayni. feed_url check korun.")
    return items  # newest first


def get_image_uri(item):
    url = item["image"]
    if not url:
        page_body, _ = http_get(item["link"])
        url = og_image(page_body.decode("utf-8", "ignore"))
    if not url:
        raise RuntimeError("News e kono image paoa jayni")
    body, ctype = http_get(url, referer=CFG["news"]["site_url"])
    mime = (ctype or "image/jpeg").split(";")[0] or "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(body).decode()}"


# ---------- card ----------
BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
BN_MONTHS = ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"]


def bn_date():
    try:
        from zoneinfo import ZoneInfo
        d = datetime.datetime.now(ZoneInfo("Asia/Dhaka"))
    except Exception:
        d = datetime.datetime.utcnow() + datetime.timedelta(hours=6)
    return f"{d.day} {BN_MONTHS[d.month - 1]} {d.year}".translate(BN_DIGITS)


def build_html(item, img_uri):
    c = CFG["card"]
    tpl = open(os.path.join(ROOT, "templates", "strip.html"), encoding="utf-8").read()
    logo_html = ""
    lp = os.path.join(ROOT, c.get("logo") or "")
    if c.get("logo") and os.path.isfile(lp):
        b64 = base64.b64encode(open(lp, "rb").read()).decode()
        logo_html = f'<img class="logo" src="data:image/png;base64,{b64}">'
    size = int(c.get("size", 1080))
    vals = dict(size=size, image=img_uri, title=html.escape(item["title"]), strip_color=c["strip_color"],
                accent_color=c["accent_color"], text_color=c["text_color"], logo_html=logo_html,
                footer_text=html.escape(c.get("footer_text", "")), date=bn_date(), max_title_h=int(size * 0.34))
    for k, v in vals.items():
        tpl = tpl.replace("{{" + k + "}}", str(v))
    return tpl


def render_card(item, out_path):
    page_html = build_html(item, get_image_uri(item))
    size = int(CFG["card"].get("size", 1080))
    pg = BR.browser().new_page(viewport={"width": size, "height": size})
    pg.set_content(page_html, wait_until="networkidle")
    pg.evaluate("document.fonts.ready.then(()=>{fit();return true})")
    pg.screenshot(path=out_path, type="jpeg", quality=92)
    pg.close()
    return out_path


# ---------- facebook ----------
def token_for(page):
    t = os.getenv(page["token_env"])
    if not t:
        raise RuntimeError(f"{page['token_env']} set kora nai")
    return t


def fb(method_path, **kw):
    r = requests.post(f"{GRAPH}/{method_path}", timeout=120, **kw)
    if r.status_code != 200:
        raise RuntimeError(f"Facebook error {r.status_code}: {r.text[:300]}")
    return r.json()


def post_card(page, item, path):
    tok = token_for(page)
    with open(path, "rb") as f:
        j = fb(f"{page['page_id']}/photos", data={"message": item["title"], "access_token": tok}, files={"source": f})
    post_id = j.get("post_id") or j.get("id")
    try:  # comment e news link
        fb(f"{post_id}/comments", data={"message": item["link"], "access_token": tok})
    except Exception as e:
        print(f"  (comment fail: {e})", file=sys.stderr)
    return post_id


def share_link(page, item):
    # caption e link thakbe na, shudhu title. Link ta 'link' field e jay, Facebook preview card banay
    return fb(f"{page['page_id']}/feed", data={"message": item["title"], "link": item["link"], "access_token": token_for(page)})


# NewsVerse BD logo (story te page avatar er jonno). strip.html e logo na thakleo eta kaj korbe.
LOGO_FALLBACK = "data:image/jpeg;base64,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"


def _logo_uri():
    """Strip.html e logo chobi thakle oita, na thakle upore deya LOGO_FALLBACK."""
    try:
        t = open(os.path.join(ROOT, "templates", "strip.html"), encoding="utf-8").read()
        m = re.search(r'class="badge"><img[^>]*src="([^"]+)"', t)
        if m:
            return m.group(1)
    except Exception:
        pass
    return LOGO_FALLBACK


def make_story(card_path, title, page_name, page_id):
    """Facebook er 'Share to Story' er moto dekhte 1080x1920 story: lal gradient, majhkhane shada post card
    (page naam + logo, news title, card chobi)."""
    uri = "data:image/jpeg;base64," + base64.b64encode(open(card_path, "rb").read()).decode()
    logo = _logo_uri()
    avatar = f'<img src="{logo}" alt="">' if logo else ""
    page_html = f"""<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@700&family=Noto+Sans+Bengali:wght@500;700&display=swap" rel="stylesheet">
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{width:1080px;height:1920px;overflow:hidden;display:flex;align-items:center;justify-content:center;
  background:linear-gradient(180deg,#5f3536 0%,#7a4142 10%,#a24e50 30%,#b14545 65%,#bd3e41 100%)}}
.card{{width:820px;background:#fff;border-radius:34px;overflow:hidden;box-shadow:0 16px 44px rgba(0,0,0,.28)}}
.head{{display:flex;align-items:center;gap:22px;padding:28px 32px 4px}}
.av{{width:96px;height:96px;border-radius:50%;border:2px solid #e3e5e8;background:#fff;display:flex;align-items:center;
  justify-content:center;overflow:hidden;flex:none}}
.av img{{width:78px;display:block}}
.name{{font:700 40px 'Inter',Arial,sans-serif;color:#111}}
.cap{{padding:10px 32px 26px;font-family:'Noto Sans Bengali','Noto Sans',sans-serif;font-weight:500;font-size:40px;
  line-height:1.45;color:#1c1e21;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}}
.img{{width:820px;height:820px;display:block}}
</style></head><body>
<div class="card">
  <div class="head"><div class="av">{avatar}</div><div class="name">{html.escape(page_name)}</div></div>
  <div class="cap">{html.escape(title)}</div>
  <img class="img" src="{uri}" alt="">
</div></body></html>"""
    out = card_path.replace(".jpg", f"_story_{page_id}.jpg")
    pg = BR.browser().new_page(viewport={"width": 1080, "height": 1920})
    pg.set_content(page_html, wait_until="networkidle")
    pg.evaluate("document.fonts.ready.then(()=>true)")
    pg.screenshot(path=out, type="jpeg", quality=92)
    pg.close()
    return out


def post_story(page, story_path):
    """Facebook Page Photo Story: age unpublished photo upload, tarpor photo_stories e publish."""
    tok = token_for(page)
    with open(story_path, "rb") as f:
        j = fb(f"{page['page_id']}/photos", data={"published": "false", "access_token": tok}, files={"source": f})
    return fb(f"{page['page_id']}/photo_stories", data={"photo_id": j["id"], "access_token": tok})


# ---------- sensitive word filter ----------
def _clusters(word):
    """Bangla/English shobdo ke akkhor-gucchho (grapheme) e bhag kore, jeno juktakkhor bhenge na jay."""
    out = []
    for ch in word:
        if out and (unicodedata.category(ch) in ("Mn", "Mc") or out[-1][-1] in "\u09cd\u200c\u200d" or ch in "\u200c\u200d"):
            out[-1] += ch
        else:
            out.append(ch)
    return out


def _split_mid(found):
    cl = _clusters(found)
    if len(cl) < 2:
        return found
    mid = max(1, len(cl) // 2)
    return "".join(cl[:mid]) + "/" + "".join(cl[mid:])


def censor(text):
    """config er sensitive_words er prottek shobder majhkhane '/' boshay. Jemon: হত্যা -> হ/ত্যা
    Ek jaygay ekbar-i bhange (lomba shobdo age match hoy)."""
    words = CFG.get("sensitive_words") or []
    if not words or not text:
        return text
    text = unicodedata.normalize("NFC", text)
    clean = {unicodedata.normalize("NFC", str(w)).strip() for w in words if str(w).strip()}
    parts = [(r"\b" if w.isascii() else "") + re.escape(w) for w in sorted(clean, key=len, reverse=True)]
    return re.sub("|".join(parts), lambda m: _split_mid(m.group(0)), text, flags=re.IGNORECASE)


# ---------- main ----------
def _main():
    st = load_state()
    items = fetch_news()
    first_run = not st["seen"]
    if first_run and not TEST_LATEST:
        st["seen"] = [i["link"] for i in items]
        save_state(st)
        print(f"Prothom run: {len(items)} ta purono news 'dekha' hishebe mark kora holo. Ekhon theke notun news post hobe.")
        return
    if TEST_LATEST:
        new = [items[0]]
    else:
        new = [i for i in reversed(items) if i["link"] not in st["seen"]]
    if not new:
        print("Notun news nai.")
        return
    skipped, new = new[:-CFG["news"]["max_per_run"]], new[-CFG["news"]["max_per_run"]:]
    st["seen"] += [i["link"] for i in skipped]
    for item in new:
        item = dict(item, title=censor(item["title"]))  # sensitive shobde '/' boshano (link bodlay na)
        print(f"\nNEWS: {item['title']}")
        card_path, story_path, ok = None, None, 0
        for page in CFG["pages"]:
            ps = st["pages"].setdefault(page["page_id"], {"count": 0, "target": random.choice(CFG["link_share_every"])})
            try:
                if ps["count"] >= ps["target"]:
                    if DRY_RUN:
                        print(f"  [DRY] {page['name']}: LINK SHARE (caption: title, link shared)")
                    else:
                        share_link(page, item)
                        print(f"  OK {page['name']}: link share")
                    ps["count"], ps["target"] = 0, random.choice(CFG["link_share_every"])
                else:
                    if not card_path:
                        out_dir = os.path.join(ROOT, "preview")
                        os.makedirs(out_dir, exist_ok=True)
                        card_path = render_card(item, os.path.join(out_dir, f"card_{len(st['seen'])}.jpg"))
                    if DRY_RUN:
                        print(f"  [DRY] {page['name']}: CARD post -> {card_path}")
                    else:
                        pid = post_card(page, item, card_path)
                        print(f"  OK {page['name']}: card post {pid}")
                    ps["count"] += 1
                    if CFG.get("story", True):  # story te-o post
                        try:
                            story_path = make_story(card_path, item["title"], page["name"], page["page_id"])
                            if DRY_RUN:
                                print(f"  [DRY] {page['name']}: STORY -> {story_path}")
                            else:
                                post_story(page, story_path)
                                print(f"  OK {page['name']}: story")
                        except Exception as e:
                            print(f"  (story fail: {e})", file=sys.stderr)
                ok += 1
            except Exception as e:
                print(f"  FAILED {page['name']}: {e}", file=sys.stderr)
        if ok or DRY_RUN:
            st["seen"].append(item["link"])
    if not DRY_RUN:
        save_state(st)


def main():
    try:
        _main()
    finally:
        BR.close()


if __name__ == "__main__":
    main()
