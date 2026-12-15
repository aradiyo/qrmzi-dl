#!/usr/bin/env python3
# qrmzi.py — download an episode from qrmzi.tv (CDNPlus server) on iPhone/iPad with a-Shell.
#
#   python3 ~/Documents/qrmzi.py "<episode link>" [quality]
#   quality: 1080 / 720 / 480 / 360 / best / ask   (default: ask)
#
# Saves to:  Files app > a-Shell > Qrmzi
# Needs only what a-Shell already has: Python 3 and ffmpeg.

import html
import os
import re
import shlex
import sys
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/18.6 Mobile/15E148 Safari/604.1")
OUT_DIR = os.path.expanduser("~/Documents/Qrmzi")
LOG = os.path.join(OUT_DIR, "last-log.txt")
os.makedirs(OUT_DIR, exist_ok=True)
_log = open(LOG, "w", encoding="utf-8")


def say(msg):
    print(msg, flush=True)
    try:
        _log.write(str(msg) + "\n"); _log.flush()
    except Exception:
        pass


def fail(msg):
    say("\n✖ " + msg)
    sys.exit(1)


def fetch(url, referer=None):
    headers = {"User-Agent": UA, "Accept-Language": "ar,en;q=0.8"}
    if referer:
        headers["Referer"] = referer
        headers["Origin"] = origin(referer)
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read().decode("utf-8", "replace")
    except Exception as e:
        fail(f"تعذّر فتح {urllib.parse.urlsplit(url).netloc}: {e}")


def origin(u):
    p = urllib.parse.urlsplit(u)
    return f"{p.scheme}://{p.netloc}"


# ---------- Dean Edwards "p,a,c,k,e,d" unpacker (used by the CDNPlus player) ----------
ALPHA = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"


def to_base(n, base):
    if n == 0:
        return "0"
    s = ""
    while n:
        s = ALPHA[n % base] + s
        n //= base
    return s


def unpack(js):
    m = re.search(r"\}\('(.*)',\s*(\d+),\s*(\d+),\s*'(.*?)'\.split\('\|'\)", js, re.S)
    if not m:
        return None
    payload, radix, count, words = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4).split("|")
    payload = payload.replace("\\'", "'").replace("\\\\", "\\")
    table = {}
    for i in range(count):
        if i < len(words) and words[i]:
            table[to_base(i, radix)] = words[i]
    return re.sub(r"\b\w+\b", lambda w: table.get(w.group(0), w.group(0)), payload)


# ---------- steps ----------
def find_player(episode_url, page):
    if "albaplayer" in episode_url:
        return episode_url
    m = re.search(r'<iframe[^>]+src="([^"]*albaplayer[^"]*)"', page) or \
        re.search(r'src="(https?://[^"]*/albaplayer/[^"]+)"', page)
    if not m:
        fail("ما لقيت المشغل في صفحة الحلقة. تأكد إنك شاركت رابط صفحة الحلقة نفسها.")
    return html.unescape(m.group(1))


def find_cdnplus_embed(player_url, player_page):
    servers = re.findall(r'href="([^"]*\?serv=\d+)"[^>]*>\s*([^<]+?)\s*<', player_page)
    cdn = next((html.unescape(u) for u, name in servers if "cdnplus" in name.lower()), None)
    page = player_page
    if cdn and cdn.rstrip("/") != player_url.rstrip("/"):
        page = fetch(cdn, referer=player_url)
    m = re.search(r'<iframe[^>]+src="(https?://[^"]*cdnplus[^"]*/embed-[^"]+)"', page) or \
        re.search(r'src="(https?://[^"]*cdnplus[^"]*/embed-[^"]+)"', page)
    if not m:
        names = ", ".join(n for _, n in servers) or "—"
        fail(f"ما لقيت سيرفر CDNPlus لهالحلقة (السيرفرات الموجودة: {names}).")
    return html.unescape(m.group(1)), cdn or player_url


def find_stream(embed_url, referer):
    page = fetch(embed_url, referer=referer)
    js = ""
    for m in re.finditer(r"eval\(function\(p,a,c,k,e,d\).*?\.split\('\|'\)[^)]*\)\)", page, re.S):
        js += (unpack(m.group(0)) or "") + "\n"
    for src in (js, page):
        m = re.search(r'(https?://[^"\'\s]+\.m3u8[^"\'\s]*)', src)
        if m:
            return m.group(1)
    if "File was deleted" in page or "not found" in page.lower():
        fail("الحلقة محذوفة من سيرفر CDNPlus.")
    fail("ما قدرت أطلع رابط الفيديو من المشغل. ممكن الموقع غيّر طريقته — أرسل الخطأ لـ Claude.")


def variants(master_url, referer):
    txt = fetch(master_url, referer=referer)
    if "#EXT-X-STREAM-INF" not in txt:
        return [(0, 0, master_url)]
    out, lines = [], [l.strip() for l in txt.splitlines()]
    for i, l in enumerate(lines):
        if not l.startswith("#EXT-X-STREAM-INF"):
            continue
        res = re.search(r"RESOLUTION=\d+x(\d+)", l)
        bw = re.search(r"(?:^|[:,])BANDWIDTH=(\d+)", l)
        j = i + 1
        while j < len(lines) and (not lines[j] or lines[j].startswith("#")):
            j += 1
        if j < len(lines):
            out.append((int(res.group(1)) if res else 0, int(bw.group(1)) if bw else 0,
                        urllib.parse.urljoin(master_url, lines[j])))
    out.sort(key=lambda v: (v[0], v[1]), reverse=True)
    return out or [(0, 0, master_url)]


def choose(vs, want):
    if len(vs) == 1:
        return vs[0]
    if want in ("best", "max"):
        return vs[0]
    if want.isdigit():
        h = int(want)
        below = [v for v in vs if v[0] and v[0] <= h]
        return below[0] if below else vs[-1]
    say("\nالجودات المتاحة:")
    for n, (h, bw, _) in enumerate(vs, 1):
        say(f"  {n}) {h or '?'}p   ~{bw // 1000} kbps")
    try:
        k = input("اختر رقم الجودة [1]: ").strip() or "1"
        return vs[max(0, min(len(vs), int(k)) - 1)]
    except Exception:
        say("(ما قدرت أسألك — بحمّل أعلى جودة)")
        return vs[0]


def title_of(page):
    m = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', page) or \
        re.search(r"<title>([^<]+)</title>", page)
    t = html.unescape(m.group(1)) if m else "qrmzi-episode"
    t = re.sub(r"\s*[-|–—]\s*موقع قرمزي.*$", "", t).strip()
    return re.sub(r'[\\/:*?"<>|]+', " ", t).strip()[:120] or "qrmzi-episode"


def main():
    args = [a for a in sys.argv[1:] if a.strip()]
    url = " ".join(args)
    if not re.search(r"https?://", url):
        try:
            url = input("الصق رابط الحلقة: ").strip()
        except Exception:
            fail("ما وصلني رابط. شغّل الاختصار من زر المشاركة في Safari وأنت في صفحة الحلقة.")
    q = [a for a in args if re.fullmatch(r"(\d{3,4}p?|best|ask)", a.strip().lower())]
    want = (q[-1].strip().lower() if q else "ask").replace("p", "")
    m = re.search(r"https?://\S+", url)
    if not m:
        fail("هذا مو رابط.")
    url = m.group(0)

    say("① أفتح صفحة الحلقة…")
    page = fetch(url)
    name = title_of(page)
    player = find_player(url, page)

    say("② أدور على سيرفر CDNPlus…")
    embed, embed_ref = find_cdnplus_embed(player, page if player == url else fetch(player, referer=url))

    say("③ أطلع رابط الفيديو…")
    master = find_stream(embed, embed_ref)
    ref = origin(embed) + "/"

    h, bw, stream = choose(variants(master, ref), want)
    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, f"{name} {h}p.mp4" if h else f"{name}.mp4")

    say(f"\n④ أحمّل: {os.path.basename(out)}")
    say("   خل a-Shell مفتوح والشاشة شغالة لين يخلص (الآيفون يوقف التطبيقات بالخلفية).\n")
    hdr = f"Referer: {ref}\r\nOrigin: {origin(embed)}\r\n"
    cmd = ("ffmpeg -hide_banner -loglevel error -stats -y "
           f"-user_agent {shlex.quote(UA)} -headers {shlex.quote(hdr)} "
           f"-i {shlex.quote(stream)} -c copy -bsf:a aac_adtstoasc -movflags +faststart {shlex.quote(out)}")
    code = os.system(cmd)
    if code != 0 or not os.path.exists(out) or os.path.getsize(out) < 100_000:
        fail("فشل التحميل. جرّب مرة ثانية — ممكن الرابط انتهت صلاحيته أو النت انقطع.")
    say(f"\n✔ خلص! {os.path.getsize(out) / 1048576:.0f} MB")
    say("   تلقاه في: تطبيق الملفات > a-Shell > Qrmzi")


if __name__ == "__main__":
    try:
        say("args: " + repr(sys.argv[1:]))
        main()
    except SystemExit:
        raise
    except Exception as e:
        import traceback
        say("خطأ غير متوقع: " + repr(e))
        say(traceback.format_exc())
        sys.exit(1)
