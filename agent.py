"""News -> Photo card (Strip Style) -> Facebook pages. 100% free.
Notun news paile: card baniye post (caption = title), comment e link.
Prottek page e 5/6 ta card er por ekta link-share (caption e link thakbe na)."""
import os, re, io, json, sys, html, base64, random, subprocess, datetime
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


def _logo_uri():
    """Page avatar er jonno strip.html er bhitor theke logo ta ney."""
    try:
        t = open(os.path.join(ROOT, "templates", "strip.html"), encoding="utf-8").read()
        m = re.search(r'class="badge"><img[^>]*src="([^"]+)"', t)
        return m.group(1) if m else ""
    except Exception:
        return ""


def make_story(card_path, title, page_name, page_id):
    """Facebook er 'Share to Story' er moto dekhte 1080x1920 story: lal gradient, majhkhane shada post card
    (page naam + logo, news title, card chobi)."""
    uri = "data:image/jpeg;base64," + base64.b64encode(open(card_path, "rb").read()).decode()
    logo = _logo_uri()
    avatar = f'<img src="{logo}" alt="">' if logo else ""
    page_html = f"""<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@700&family=Hind+Siliguri:wght@500;700&display=swap" rel="stylesheet">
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
.cap{{padding:10px 32px 26px;font-family:'Hind Siliguri','Noto Sans Bengali',sans-serif;font-weight:500;font-size:40px;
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
