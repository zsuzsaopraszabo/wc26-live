#!/usr/bin/env python3
"""AETF Open European Cup 2026 (Poreč) - sportdata scan -> live.json / prog.json / ord.json -> rebuilt pages.
Runs in GitHub Actions every 10 minutes. Never overwrites good data with empty data."""
import json, os, re, sys, time, datetime, unicodedata
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = HERE
D = HERE
BASE = "https://www.sportdata.org/taekwondo_itf/set-online/"
VER = 773
TZ = ZoneInfo("Europe/Zagreb")
END = datetime.datetime(2026, 12, 14, 0, 0, tzinfo=TZ)
SES = requests.Session()
SES.headers["User-Agent"] = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
LAST = [0.0]
T0 = time.time()
BUDGET = 420
STAT = {"ok": 0, "fail": 0}


def jl(name, default):
    try:
        return json.load(open(os.path.join(D, name) if not os.path.isabs(name) else name))
    except Exception:
        return default


def jw(name, obj):
    json.dump(obj, open(os.path.join(D, name), "w"), ensure_ascii=False, separators=(",", ":"))


def get(path, tries=2):
    for k in range(tries):
        if time.time() - T0 > BUDGET:
            return ""
        wait = 1.3 - (time.time() - LAST[0])
        if wait > 0:
            time.sleep(wait)
        try:
            r = SES.get(BASE + path, timeout=40)
            LAST[0] = time.time()
            t = r.text
            if r.status_code == 200 and "Rate Limit" not in t and "Waiting Room" not in t and len(t) > 1500:
                STAT["ok"] += 1
                return t
            print("bad response", r.status_code, len(t), ("RATE" if "Rate Limit" in t else "WAIT" if "Waiting" in t else ""), flush=True)
            if "Rate Limit" in t:
                time.sleep(12)
        except Exception as e:
            print("fetch error", e, file=sys.stderr)
            time.sleep(3)
    return ""


def nk(s):
    s = unicodedata.normalize("NFC", s or "").upper()
    return " ".join(sorted(re.findall(r"[^\W\d_]+", s)))


def toks(s):
    return set(re.findall(r"[^\W\d_]+", unicodedata.normalize("NFC", s or "").upper()))


def tm(t):
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def hm(x):
    x = int(round(x))
    return "%02d:%02d" % (x // 60, x % 60)


# ---------------------------------------------------------------- catalog
def catalog(blocks):
    """code -> (type, catid). type p = point list, x = bracket"""
    cat = {}
    t = get("veranstaltung_info_main.php?active_menu=calendar&vernr=%d&ver_info_action=catauslist" % VER)
    if t:
        soup = BeautifulSoup(t, "html.parser")
        for a in soup.find_all("a", href=True):
            if "auslosungcat" not in a["href"]:
                continue
            m = re.match(r"\s*(\d{5}(?:-\d)?)", a.get_text())
            c = re.search(r"catid=(\d+)", a["href"])
            if m and c:
                cat[m.group(1)] = ("p" if "punkte" in a["href"] else "x", c.group(1))
    for b in blocks:
        if b[4] not in cat:
            cat[b[4]] = ("p" if "Special" in b[5] else "x", str(b[7]))
    return cat


# ---------------------------------------------------------------- parsing
def who(it):
    ci = it.select_one(".tournament-bracket__caption_info")
    n = ""
    if ci is not None:
        for ch in ci.children:
            n = ch.get_text() if hasattr(ch, "get_text") else str(ch)
            n = n.strip()
            break
    cc = it.select_one(".tournament-bracket__code")
    cc = cc.get_text().strip() if cc else ""
    return (n + "|" + cc) if n else ""


def parse_bracket(html):
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(" ")
    heads = []
    for h in re.findall(r"Main Tree Pool \d+|Poolwinner Tree", text):
        if not heads or heads[-1] != h:
            heads.append(h)
    bs = [b for b in soup.find_all(class_=lambda c: c and re.search(r"tournament-bracket-\d+", c))]
    pools = []
    for i, b in enumerate(bs):
        R = [[who(it) for it in r.select(".tournament-bracket__item")] for r in b.select(".tournament-bracket__round")]
        pools.append(R)
    return heads, pools


def prog_from_pools(heads, pools):
    o = {}
    for i, R in enumerate(pools):
        names = set()
        for r in R:
            for x in r:
                if x:
                    names.add(x)
        done, rd = 0, None
        for ri, r in enumerate(R):
            for j in range(0, len(r) - 1, 2):
                a, z = r[j], r[j + 1]
                if not a or not z:
                    continue
                nx = R[ri + 1] if ri + 1 < len(R) else None
                if nx and any(x and (x == a or x == z) for x in nx):
                    done += 1
                elif rd is None:
                    rd = ri + 1
        key = heads[i].replace("Main Tree Pool ", "P") if i < len(heads) else "P%d" % (i + 1)
        o[key] = [done, max(len(names) - 1, 0), rd]
    return o


def podium(pools, o):
    if not pools or not o or not all(v[2] is None for v in o.values()):
        return None
    T = pools[-1]
    L = len(T)
    if L < 2:
        return None
    w = next((x for x in T[L - 1] if x), None)
    f = [x for x in T[L - 2] if x]
    s = next((x for x in f if x != w), None)
    br = [x for x in T[L - 3] if x and x not in f] if L >= 3 else []
    if w and s:
        return [w, s] + br[:2]
    return None


def parse_points(html):
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    for r in soup.find_all("tr"):
        tds = [re.sub(r"\s+", " ", td.get_text()).strip() for td in r.find_all("td")]
        if tds and re.fullmatch(r"\d+", tds[0] or "") and len(tds) > 2:
            rows.append(tds)
    return rows


def split_name(s):
    n, _, cc = s.partition("|")
    return n, cc


# ---------------------------------------------------------------- Hungarian order
def order_for(entry_name, code, start, end, typ, data, n_block):
    """returns dict o/t/s for one Hungarian entry or None"""
    dur = tm(end) - tm(start)
    me = toks(entry_name)
    if typ == "p":
        rows = data
        if not rows:
            return None
        idx = None
        for i, r in enumerate(rows):
            if me and me <= toks(r[1] if len(r) > 1 else ""):
                idx = i
                break
        if idx is None:
            return None
        tot = len(rows)
        t = tm(start) + (idx + 0.5) * dur / tot
        res = {"o": "%d. induló a(z) %d versenyzőből" % (idx + 1, tot), "t": hm(t)}
        sc = rows[idx][-1]
        if sc and re.fullmatch(r"[\d.,]+", sc):
            res["s"] = "Pontszám: " + sc
            res.pop("t", None)
        return res
    heads, pools = data
    if not pools:
        return None
    total_bouts = max(sum(len({x for r in R for x in r if x}) for R in pools) - len(pools), 1)
    slot = dur / total_bouts
    npools = len(pools)
    # global bout list in order: pool by pool, round by round (real bouts only)
    order = []
    for pi, R in enumerate(pools):
        for ri, r in enumerate(R):
            for j in range(0, len(r) - 1, 2):
                if ri == 0 and (not r[j] or not r[j + 1]):
                    continue
                order.append((pi, ri, j // 2))
    for pi, R in enumerate(pools):
        found = None
        for ri, r in enumerate(R):
            for j, x in enumerate(r):
                if x and me and me <= toks(split_name(x)[0]):
                    found = (ri, j)
        if not found:
            continue
        ri, j = found  # last round where the name appears
        r0 = R[0]
        j0 = next((jj for jj, x in enumerate(r0) if x and me <= toks(split_name(x)[0])), None)
        label = ("Pool %d/%d · " % (pi + 1, npools)) if npools > 1 else ""
        res = {}
        # status
        nxt = R[ri + 1] if ri + 1 < len(R) else None
        pair = R[ri][j ^ 1] if (j ^ 1) < len(R[ri]) else ""
        if nxt is not None and any(x and (x == R[ri][j]) for x in nxt):
            res["s"] = "Tovább a %d. körbe" % (ri + 2)
        elif nxt is not None and pair and any(x == pair for x in nxt):
            res["s"] = "Kiesett (%d. kör)" % (ri + 1)
        # first / next pending bout position
        has_opp = j0 is not None and (j0 ^ 1) < len(r0) and bool(r0[j0 ^ 1])
        if has_opp:
            key = (pi, 0, j0 // 2)
            txt = "%s1. kör, %d. mérkőzés" % (label, sum(1 for k in order if k[0] == pi and k[1] == 0 and k[2] <= j0 // 2))
        elif j0 is not None:
            key = (pi, 1, j0 // 4)
            txt = "%serőnyerő: az 1. körben nem küzd, a 2. körben lép először pástra" % label
        else:
            continue
        if ri > 0 and "s" not in res:
            res["s"] = "Jelenleg a %d. körben" % (ri + 1)
        if key in order and ri == 0 and "s" not in res:
            res["t"] = hm(tm(start) + (order.index(key) + 0.5) * slot)
        res["o"] = txt
        return res
    return None


# ---------------------------------------------------------------- main
def main():
    now = datetime.datetime.now(TZ)
    if now > END:
        print("event over, nothing to do")
        return
    blocks = jl(os.path.join(HERE, "ec_blocks.json"), [])
    hu = jl(os.path.join(HERE, "ec_hu.json"), [])
    live = jl("ec_live.json", {"updated": "", "done": {}, "closed": [], "closedAt": {}})
    prog = jl("ec_prog.json", {"updated": "", "c": {}})
    ordd = jl("ec_ord.json", {})
    today = now.strftime("%Y-%m-%d")
    nowm = now.hour * 60 + now.minute
    cat = catalog(blocks)
    hu_codes = {r[2] for r in hu}
    B = {b[4]: b for b in blocks}
    todo = []
    for b in blocks:
        code = b[4]
        if code in live["done"]:
            continue
        hu_today = code in hu_codes and b[0] in (today, (now + datetime.timedelta(days=1)).strftime("%Y-%m-%d"))
        live_now = b[0] == today and tm(b[2]) - 45 <= nowm <= tm(b[3]) + 150
        if hu_today or live_now:
            todo.append(code)
    print("scan", len(todo), "categories", flush=True)
    scanned = {}
    for code in todo:
        typ, cid = cat[code]
        if typ == "p":
            html = get("popup_auslosung_main.php?popup_action=auslosungcatpunkte&catid=%s&verid=%d" % (cid, VER))
            if not html:
                continue
            rows = parse_points(html)
            scanned[code] = (typ, rows)
            sc = [r for r in rows if (r[-1] or "") and re.fullmatch(r"[\d.,]+", r[-1])]
            if rows:
                old = prog["c"].get(code, {}).get("P1", [0, 0, None])
                prog["c"][code] = {"P1": [max(old[0], len(sc)), len(rows), None]}
                if len(sc) == len(rows) and len(rows) >= 3:
                    vals = sorted(((float(r[-1].replace(",", ".")), r[1]) for r in sc), reverse=True)
                    if len({v for v, _ in vals[:4]}) >= len(vals[:4]):  # no ties in top places -> safe
                        live["done"][code] = [[i + 1, nm.split("(")[0].strip(), (re.search(r"\b([A-Z]{3})\)", nm) or [None, ""])[1]] for i, (_, nm) in enumerate(vals[:3])]
        else:
            html = get("popup_mitschrift_main.php?popup_action=auslosungcatxml&catid=%s&verid=%d" % (cid, VER))
            if not html:
                continue
            heads, pools = parse_bracket(html)
            if not pools:
                continue
            scanned[code] = (typ, (heads, pools))
            o = prog_from_pools(heads, pools)
            old = prog["c"].get(code, {})
            for k, v in o.items():
                if k in old:
                    v[0] = max(v[0], old[k][0])
            prog["c"][code] = o
            pod = podium(pools, o)
            if pod:
                live["done"][code] = [[i + 1] + list(split_name(x)) for i, x in enumerate(pod)]
    # Hungarian order / status
    for code, (typ, data) in scanned.items():
        b = B[code]
        for ci, name, c in hu:
            if c != code or code[0] in "67":
                continue
            r = order_for(name, code, b[2], b[3], typ, data, b[6])
            if r:
                ordd[code + "|" + name] = r
    stamp = now.strftime("%Y-%m-%d %H:%M")
    if STAT["ok"] < 2:
        print("no sportdata data fetched - keeping old data, no timestamp change")
        return
    live["updated"] = stamp
    live["updatedLabel"] = now.strftime("%H:%M")
    prog["updated"] = stamp
    jw("ec_live.json", live)
    jw("ec_prog.json", prog)
    jw("ec_ord.json", ordd)
    build(blocks, hu, live, prog, ordd)
    print("fetch ok", STAT["ok"], "secs", int(time.time() - T0))
    print("ok", stamp, "podiums", len(live["done"]))


def build(blocks, hu, live, prog, ordd):
    clubs = jl(os.path.join(HERE, "ec_clubs.json"), [])
    # --- hall board
    data = "const BLOCKS=%s;\nconst LIVE=%s;\nconst PROG=%s;\nconst DELAY={};\nconst FINAL=false;\n" % (
        json.dumps(blocks, ensure_ascii=False, separators=(",", ":")), json.dumps(live, ensure_ascii=False, separators=(",", ":")), json.dumps(prog, separators=(",", ":")))
    open(os.path.join(ROOT, "ec26hall.html"), "w").write(open(os.path.join(HERE, "ec_board_tpl.html")).read().replace("/*DATA*/", data))
    # --- hungarian page
    B = {b[4]: b for b in blocks}

    def cat(t):
        t = t.replace("Individual Male", "Férfi egyéni").replace("Individual Female", "Női egyéni").replace("Team Male", "Férfi csapat").replace("Team Female", "Női csapat")
        for a, b in [("Special Technique", "speciális technika"), ("Pattern", "formagyakorlat"), ("Sparring", "küzdelem"), ("years", "év"), ("over ", "")]:
            t = t.replace(a, b)
        t = re.sub(r"(\d+)-(\d+) év", r"\1–\2 év", t)
        t = re.sub(r"(\d+) to (\d+) kg", r"\1–\2 kg", t)
        t = re.sub(r"up to (\d+) kg", r"–\1 kg", t)
        t = re.sub(r"(?<![\d–])(\d+) kg$", r"+\1 kg", t) if " to " not in t else t
        t = re.sub(r"(\d)\.-(\d)", r"\1.–\2", t).replace("4. Gup - Dan", "4. Gup–Dan")
        return re.sub(r"\s+", " ", t).strip()

    ent = []
    for ci, n, code in hu:
        b = B[code]
        team = code[0] in "67"
        k = "te" if team else ("sp" if "Sparring" in b[5] else "tm" if "Special" in b[5] else "pt")
        name, members = n, None
        if team:
            m = re.match(r"SASOK SE TEAM -([FM])-.*\((.*)\)", n)
            members = m.group(2)
            name = "Sasok SE csapat"
        e = dict(name=name, club=clubs[ci], code=code, date=b[0], ring=b[1], start=b[2], end=b[3], n=b[6], cat=cat(b[5]), k=k, team=team)
        if members:
            e["members"] = members
        ent.append(e)
    ent.sort(key=lambda e: (e["date"], e["start"], e["ring"]))
    data = "const ENT=%s;\nconst LIVE=%s;\nconst ORD=%s;\n" % (
        json.dumps(ent, ensure_ascii=False, separators=(",", ":")), json.dumps(live, ensure_ascii=False, separators=(",", ":")), json.dumps(ordd, ensure_ascii=False, separators=(",", ":")))
    html = open(os.path.join(HERE, "ec_hu_tpl.html")).read().replace("/*DATA*/", data)
    html = html.replace("/*AUTORELOAD*/", "setTimeout(function(){try{var u=new URL(location.href);u.searchParams.set('v',Date.now());location.replace(u.toString())}catch(e){}},5*60*1000);")
    open(os.path.join(ROOT, "ec26hu.html"), "w").write(html)


if __name__ == "__main__":
    main()
