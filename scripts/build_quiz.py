"""동네 AI 모의고사 — 이번 주 GenRank.com 측정 답변으로 지역별·전국판 문제를 자동 출제.
출처: GenRank.com (Source: GenRank.com). API를 부르지 않고 fetch.py가 저장한 docs/data 만 읽음.
같은 주·같은 지역이면 언제 만들어도 같은 문제(주차+지역을 씨앗으로 쓰는 난수).
사용: python scripts/build_quiz.py
"""
import json
import os
import random
import re
import shutil
import sys
import urllib.parse
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_pages import HEAD, FOOT, MODEL, SITE, region_label, slugify, src_label  # noqa: E402
import html  # noqa: E402
from datetime import timedelta  # noqa: E402
E = html.escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "docs", "data")
OUT = os.path.join(DATA, "quiz")
GR = "https://www.genrank.com/ko-kr"

# 문제로 쓰기 좋은 생활 업종(앞쪽일수록 자주 나옴)
PREF = ["places-cafes", "places-dining-korean", "services-beauty-hair", "places-dining", "places-dining-japanese",
        "services-beauty-nails", "places-dining-chinese", "services-fitness-gyms", "services-events-florists",
        "places-study-cafes", "services-fitness-yoga", "places-dining-western", "services-pets-vets",
        "services-beauty-barber", "services-events-photography", "services-pets-grooming"]
# 받침 유무에 따른 조사
def josa(word, pair):
    w = re.sub(r"[^가-힣A-Za-z0-9]", "", word or "")
    if not w:
        return pair[1]
    ch = w[-1]
    if "가" <= ch <= "힣":
        has = (ord(ch) - 0xAC00) % 28 != 0
    else:
        has = ch.lower() in "lmn" or ch in "013678"
    return pair[0] if has else pair[1]


def J(word, pair):  # 단어+조사
    return f"{word}{josa(word, pair)}"


def mname(mid, models):
    return MODEL.get(mid) or next((m["name"] for m in models if m["id"] == mid), mid)


class Item:
    def __init__(self, slug, r, leaf, it, leafname):
        self.slug, self.r, self.leaf, self.it, self.leafname = slug, r, leaf, it, leafname
        self.region = region_label(r)
        self.ok = [m["id"] for m in it["models"] if (it["resp"].get(m["id"]) or {}).get("ok")]
        self.hits = {}
        for mid in self.ok:
            for eid, rank in it["resp"][mid]["top"]:
                self.hits.setdefault(eid, {})[mid] = rank
        self.m4 = {}
        for eid, per in (it.get("cells") or {}).items():
            self.m4[eid] = sum(c[1] for mid, c in per.items() if mid in self.ok)
        self.names = it["names"]
        self.qurl = f"{GR}/q/{it['slug']}"

    def eurl(self, eid):
        s = (self.it.get("slugs") or {}).get(eid) or f"{slugify(self.names.get(eid, ''))}-{self.slug}"
        return f"{GR}/e/{urllib.parse.quote(s)}"

    def shop(self, eid):
        """정답 가게: GenRank.com 원자료와 지도 검색 주소"""
        name = self.names.get(eid, "")
        q = urllib.parse.quote(f"{self.region} {name}")
        return {"name": name, "gr": self.eurl(eid), "naver": f"https://map.naver.com/p/search/{q}",
                "kakao": f"https://map.kakao.com/?q={q}"}

    def base(self):
        return {"region": self.region, "rslug": self.slug, "leaf": self.leaf, "leafname": self.leafname,
                "ask": self.it["q"], "week": self.it.get("week"), "mv": self.it.get("mv"), "n": len(self.ok),
                "src": self.qurl, "cat": f"{GR}/c/{self.leaf}/r/{self.slug}"}


def pick_others(rng, pool, k, exclude):
    pool = [p for p in dict.fromkeys(pool) if p not in exclude]
    rng.shuffle(pool)
    return pool[:k]


def finish(rng, q, correct, wrong, urls=None):
    opts = [correct] + wrong
    rng.shuffle(opts)
    q["options"] = opts
    q["answer"] = opts.index(correct)
    if urls:  # 보기마다 GenRank.com 원자료
        q["olinks"] = [urls.get(o) for o in opts]
    return q


# ---------- 문제 유형 ----------
def t_most(rng, x):
    """가장 많은 AI가 고른 가게"""
    if len(x.ok) < 4:
        return None
    ranked = sorted(x.hits.items(), key=lambda kv: -len(kv[1]))
    if not ranked or len(ranked[0][1]) < 2 or (len(ranked) > 1 and len(ranked[1][1]) >= len(ranked[0][1])):
        return None
    top, by = ranked[0]
    low = [e for e, b in x.hits.items() if len(b) <= 1 and x.names.get(e)]
    if len(low) < 3:
        return None
    we = pick_others(rng, low, 3, {top})
    wrong = [x.names[e] for e in we]
    q = x.base()
    q.update({"type": "most", "tag": "가장 많이 고른 곳",
              "prompt": f"손님이 AI에게 “{x.it['q']}”라고 물었습니다. 이번 주 AI {len(x.ok)}곳 가운데 가장 많은 AI가 추천한 가게는?",
              "explain": f"{x.names[top]} — AI {len(by)}곳이 추천했습니다(" + ", ".join(f"{mname(m, x.it['models'])} {r}번째" for m, r in by.items()) +
                         "). 나머지 보기의 가게는 AI 1곳만 추천했습니다.",
              "links": [[f"{x.names[top]} (GenRank.com)", x.eurl(top)]], "shop": x.shop(top)})
    return finish(rng, q, x.names[top], wrong, {x.names[e]: x.eurl(e) for e in [top] + we})


def t_only(rng, x):
    """단 한 AI만 고른 가게 — 그 AI는?"""
    if len(x.ok) < 4:
        return None
    cand = [(e, next(iter(b.items()))) for e, b in x.hits.items() if len(b) == 1 and x.names.get(e)]
    if not cand:
        return None
    # 정답 AI가 한쪽으로 쏠리지 않게: AI를 먼저 고르고, 그 AI의 단독 추천 가운데 소견 문장이 있는 가게를 우선
    by_m = {}
    for c in cand:
        by_m.setdefault(c[1][0], []).append(c)
    mid0 = rng.choice(sorted(by_m))
    cs = sorted(by_m[mid0], key=lambda c: -int(bool((x.it["resp"][mid0].get("say") or {}).get(c[0]))))
    e, (mid, rank) = cs[0]
    name = x.names[e]
    wrong = [mname(m, x.it["models"]) for m in pick_others(rng, [m for m in x.ok if m != mid], 3, set())]
    if len(wrong) < 3:
        return None
    say = (x.it["resp"][mid].get("say") or {}).get(e)
    q = x.base()
    q.update({"type": "only", "tag": "단 하나의 AI",
              "prompt": f"“{x.it['q']}” — {J(name, ('을', '를'))} 추천한 AI는 {len(x.ok)}곳 중 단 한 곳뿐이었습니다. 어느 AI일까요?",
              "explain": f"{mname(mid, x.it['models'])}만 {J(name, ('을', '를'))} {rank}번째로 추천했습니다. 이번 주 AI가 꼽은 가게 대부분이 이렇게 AI 한 곳에만 나옵니다.",
              "reveal_quote": [mname(mid, x.it["models"]), say] if say and "|" not in say else None,
              "links": [[f"{name} (GenRank.com)", x.eurl(e)]], "shop": x.shop(e)})
    return finish(rng, q, mname(mid, x.it["models"]), wrong)


def t_blank(rng, x):
    """AI 답변 문장의 빈칸"""
    rows = []
    for mid in x.ok:
        for e, s in (x.it["resp"][mid].get("say") or {}).items():
            name = x.names.get(e)
            if name and len(name) >= 2 and name in s and len(s) >= 25 and "|" not in s and s.count(name) == 1:
                rows.append((mid, e, s))
    if not rows:
        return None
    mid, e, s = rng.choice(rows)
    name = x.names[e]
    others = [x.names[o] for o in x.hits if o != e and x.names.get(o) and x.names[o] not in s and name not in x.names[o]]
    byname = {x.names[o]: x.eurl(o) for o in x.hits if x.names.get(o)}
    wrong = pick_others(rng, others, 3, {name})
    if len(wrong) < 3:
        return None
    masked = s.replace(name, "○○○")
    q = x.base()
    q.update({"type": "blank", "tag": "AI 답변 빈칸",
              "prompt": f"다음은 이번 주 {J(mname(mid, x.it['models']), ('이', '가'))} “{x.it['q']}”에 답한 문장입니다. 빈칸에 들어갈 가게는?",
              "quote": [mname(mid, x.it["models"]), masked],
              "explain": f"정답은 {name}. AI는 답변에 이렇게 가게를 소개했습니다 — 손님이 읽는 문장이 곧 가게의 첫인상입니다.",
              "links": [[f"{name} (GenRank.com)", x.eurl(e)], ["답변 원문 (GenRank.com)", x.qurl]], "shop": x.shop(e)})
    return finish(rng, q, name, wrong, byname)


ALL_LABELS = ["네이버 지도·플레이스", "네이버 블로그", "네이버 카페", "당근", "인스타그램", "유튜브", "카카오맵·카카오 채널",
              "맛집 정보 사이트", "구글(지도 등)", "공공기관·지자체", "개인 블로그", "업종 정보·예약 사이트", "언론 기사", "온라인 커뮤니티"]


def t_source(rng, x):
    """그 AI가 가장 많이 인용한 자료"""
    opts = []
    for mid in x.ok:
        cnt = {}
        for d, t in x.it["resp"][mid].get("cite") or []:
            lb = src_label(d, t)
            if lb in ("기타 웹사이트", "GenRank.com", "네이버(기타)"):
                continue
            cnt[lb] = cnt.get(lb, 0) + 1
        if cnt:
            best = sorted(cnt.items(), key=lambda kv: -kv[1])
            if len(best) == 1 or best[0][1] > best[1][1]:
                opts.append((mid, best[0][0], set(cnt)))
    if not opts:
        return None
    mid, lb, used = rng.choice(opts)
    wrong = pick_others(rng, ALL_LABELS, 3, used | {lb})
    q = x.base()
    q.update({"type": "source", "tag": "AI의 참고 자료",
              "prompt": f"{J(mname(mid, x.it['models']), ('은', '는'))} “{x.it['q']}”에 답하며 어떤 자료를 가장 많이 인용했을까요?",
              "explain": f"{J(mname(mid, x.it['models']), ('은', '는'))} 이번 주 이 질문에서 {J(lb, ('을', '를'))} 가장 많이 인용했습니다. 가게가 이 AI에 나오려면 이 자료부터 챙겨야 합니다.",
              "links": [["인용 출처 원자료 (GenRank.com)", x.qurl]]})
    return finish(rng, q, lb, wrong)


def t_count(rng, x):
    """몇 곳의 AI가 골랐나"""
    cand = [(e, b) for e, b in x.hits.items() if 2 <= len(b) <= len(x.ok) and x.names.get(e)]
    if not cand or len(x.ok) < 4:
        return None
    e, b = rng.choice(cand)
    h = len(b)
    nums = [k for k in range(1, len(x.ok) + 1) if k != h]
    wrong = [f"{k}곳" for k in sorted(pick_others(rng, nums, 3, set()))]
    name = x.names[e]
    q = x.base()
    q.update({"type": "count", "tag": "추천한 AI 수",
              "prompt": f"“{x.it['q']}” — {J(name, ('을', '를'))} 추천한 AI는 {len(x.ok)}곳 중 몇 곳일까요?",
              "explain": f"{len(x.ok)}곳 중 {h}곳(" + ", ".join(mname(m, x.it["models"]) for m in b) + f"). 최근 4주 동안에는 모두 {x.m4.get(e, 0)}번 추천됐습니다.",
              "links": [[f"{name} (GenRank.com)", x.eurl(e)]], "shop": x.shop(e)})
    return finish(rng, q, f"{h}곳", wrong)


def spread(x):
    """한 가게로 의견이 모인 정도 = 가장 많이 꼽힌 가게의 AI 수"""
    return max((len(b) for b in x.hits.values()), default=0)


def t_versus(rng, x, y):
    if len(x.ok) < 5 or len(y.ok) < 5:
        return None
    a, b = spread(x), spread(y)
    if abs(a - b) < 2:
        return None
    win, lose = (x, y) if a > b else (y, x)
    q = win.base()
    q.update({"type": "versus", "tag": "동네 대결",
              "prompt": f"{win.leafname} 추천을 물었을 때, AI들의 의견이 한 가게로 더 많이 모인 동네는?",
              "explain": f"{win.region}에서는 한 가게를 AI {spread(win)}곳이 함께 꼽았고, {lose.region}에서는 가장 많이 꼽힌 가게도 AI {spread(lose)}곳에 그쳤습니다.",
              "links": [[f"{win.region} {win.leafname} (GenRank.com)", win.qurl], [f"{lose.region} {lose.leafname} (GenRank.com)", lose.qurl]]})
    return finish(rng, q, win.region, [lose.region])


ORDER = [t_most, t_blank, t_only, t_source, t_count]


def build_set(rng, items, neighbors, label):
    """한 회차 6문제: 서로 다른 업종에서 유형을 돌아가며 출제, 마지막은 동네 대결"""
    pool = sorted(items, key=lambda x: (PREF.index(x.leaf) if x.leaf in PREF else 99, rng.random()))
    used_leaf, qs = set(), []
    for fn in ORDER:
        for x in pool:
            if x.leaf in used_leaf and len(used_leaf) < len(pool):
                continue
            q = fn(rng, x)
            if q:
                qs.append(q)
                used_leaf.add(x.leaf)
                break
    # 동네 대결
    for x in pool:
        ys = [y for y in neighbors if y.leaf == x.leaf and y.slug != x.slug]
        rng.shuffle(ys)
        for y in ys[:12]:
            q = t_versus(rng, x, y)
            if q:
                qs.append(q)
                break
        if len(qs) >= 6:
            break
    # 부족하면 채움
    for x in pool:
        if len(qs) >= 6:
            break
        for fn in (t_count, t_only, t_most, t_blank):
            q = fn(rng, x)
            if q and all(q["prompt"] != p["prompt"] for p in qs):
                qs.append(q)
                break
    return qs[:6]


# ---------- 동네 탐방 코스: 이번 주 AI 의견이 가장 많이 모인 가게를 시간 순으로 엮어 지도 경로·일정으로 ----------
COURSE = [("11:30", "점심", ["places-dining-korean", "places-dining", "places-dining-japanese", "places-dining-chinese", "places-dining-western"]),
          ("13:00", "커피와 빵", ["places-cafes"]),
          ("14:30", "들러 갈 곳", ["services-events-florists", "services-events-photography", "places-study-cafes"])]


def short_say(x, eid):
    """그 가게를 소개한 AI 답변 가운데 짧은 한 문장"""
    best = None
    for mid in x.ok:
        say = (x.it["resp"][mid].get("say") or {}).get(eid)
        if not say or "|" in say:
            continue
        t = re.sub(r"\[[^\]]{1,14}\]\s*", "", say.strip())  # [강조 표시 시작] 같은 표시 제거
        t = re.sub(r"\*\*|__", "", t)
        t = re.sub(r"^[^:：]{1,40}[:：]\s*", "", t)
        t = re.split(r"(?<=[.!?])\s", t)[0]
        if not (12 <= len(t) <= 120) or not re.search(r"(다|요)[.!]?$|\.$", t):
            continue
        if re.search(r"\d{2,4}-\d{3,4}-\d{4}|평점|별점|리뷰 \d", t):  # 소개 문장만(연락처·평점 나열 제외)
            continue
        if best is None or len(t) < len(best[1]):
            best = (mname(mid, x.it["models"]), t)
    return best


def make_course(xs):
    by_leaf = {x.leaf: x for x in xs}
    stops = []
    for when, label, cands in COURSE:
        pick = None
        for leaf in cands:
            x = by_leaf.get(leaf)
            if not x or len(x.ok) < 4 or not x.hits:
                continue
            eid, by = max(((e, b) for e, b in x.hits.items() if x.names.get(e)),
                          key=lambda kv: (len(kv[1]), x.m4.get(kv[0], 0)), default=(None, None))
            if eid and (pick is None or len(by) > pick[2]):
                pick = (x, eid, len(by), by)
        if not pick:
            continue
        x, eid, k, by = pick
        st = x.shop(eid)
        st.update({"when": when, "label": label, "leaf": x.leaf, "rslug": x.slug, "leafname": x.leafname, "k": k, "of": len(x.ok),
                   "ais": [mname(m, x.it["models"]) for m in by], "m4": x.m4.get(eid, 0), "q": x.qurl, "ask": x.it["q"],
                   "say": short_say(x, eid)})
        stops.append(st)
    if len(stops) < 2:
        return None
    region = xs[0].region
    pts = [urllib.parse.quote(f"{region} {s['name']}") for s in stops]
    route = (f"https://www.google.com/maps/dir/?api=1&origin={pts[0]}&destination={pts[-1]}&travelmode=walking"
             + (f"&waypoints={'%7C'.join(pts[1:-1])}" if len(pts) > 2 else ""))
    return {"slug": xs[0].slug, "region": region, "stops": stops, "route": route, "page": f"course/{xs[0].slug}/",
            "score": sum(s["k"] for s in stops)}


def region_fact(xs):
    """이 동네 이번 주: AI가 꼽은 가게 가운데 AI 한 곳에만 나온 비율"""
    tot = one = 0
    for x in xs:
        for b in x.hits.values():
            tot += 1
            one += len(b) == 1
    return {"shops": tot, "one": one, "pct": round(one * 100 / tot, 1) if tot else 0, "leaves": len(xs)}


def next_sat(week):
    y, m, d = map(int, week.split("-"))
    t = date(y, m, d) + timedelta(days=1)
    while t.weekday() != 5:
        t += timedelta(days=1)
    return t


def wkfmt(week):
    return f"{int(week[:4])}. {int(week[5:7])}. {int(week[8:])}."


def stop_html(i, st):
    dots = "".join("●" if j < st["k"] else '<span class="off">●</span>' for j in range(st["of"]))
    say = ""
    if st.get("say"):
        say = f'<blockquote class="c-say">“{E(st["say"][1])}” <cite>— {E(st["say"][0])}</cite></blockquote>'
    ais = E(", ".join(st["ais"]))
    return (f'<li class="c-stop"><div class="c-when"><b>{E(st["when"])}</b><span>{E(st["label"])}</span></div>'
            f'<div class="c-body"><h2>{i}. {E(st["name"])} <small>{E(st["leafname"])}</small></h2>'
            f'<p class="c-ai"><span class="dots" role="img" aria-label="AI {st["of"]}곳 중 {st["k"]}곳">{dots}</span> '
            f'AI {st["of"]}곳 중 <b>{st["k"]}곳</b>이 추천({ais}) · 최근 4주 {st["m4"]}번</p>{say}'
            f'<p class="c-links"><a class="btn" href="{E(st["naver"])}" target="_blank" rel="noopener">네이버 지도</a> '
            f'<a class="btn" href="{E(st["kakao"])}" target="_blank" rel="noopener">카카오맵</a> '
            f'<a href="{E(st["gr"])}" target="_blank" rel="noopener">GenRank.com 가게 원자료 ↗</a> '
            f'<span>· 질문 “<a href="{E(st["q"])}" target="_blank" rel="noopener">{E(st["ask"])}</a>”</span> '
            f'<span>· <a href="../../r/{E(st["rslug"])}/{E(st["leaf"])}/">이 질문 주간 정리</a></span></p></div></li>')


def course_page(c, fact, week, kno):
    slug, region = c["slug"], c["region"]
    root = "../../"
    url = f"{SITE}course/{slug}/"
    sat = next_sat(week)
    wk = wkfmt(week)
    rows = "".join(stop_html(i, st) for i, st in enumerate(c["stops"], 1))
    stops_txt = " → ".join(s["name"] for s in c["stops"])
    body = (f'<nav class="crumbs"><a href="{root}">동네 AI 모의고사</a> › <a href="{root}r/{E(slug)}/">{E(region)}</a> › 탐방 코스</nav>'
            f'<article class="paper static-paper course">'
            f'<p class="exam-kicker">제{kno}회 동네 AI 모의고사 부록 · {E(wk)} 주 측정</p>'
            f'<h1 class="static-h1">{E(region)}<br><em>AI가 함께 고른 반나절 코스</em></h1>'
            f'<p class="lead">이번 주 {E(region)}에서 손님이 AI 6곳에 업종별 추천을 물었을 때, <b>가장 많은 AI가 함께 꼽은 가게</b>만 골라 '
            f'점심 → 커피 → 들를 곳 순서로 엮었습니다. 이 동네 AI 추천 가게 {fact["shops"]:,}곳 가운데 <b>{fact["pct"]}%는 AI 한 곳에만</b> '
            f'나왔으니, 여러 AI가 겹쳐 고른 곳은 드뭅니다.</p>'
            f'<ol class="c-list">{rows}</ol>'
            f'<div class="c-act"><a class="btn-primary btn-link" href="{E(c["route"])}" target="_blank" rel="noopener">걷는 경로를 지도로 열기</a> '
            f'<a class="btn" href="course.ics" download>{sat.month}월 {sat.day}일(토) 일정에 넣기</a> '
            f'<a class="btn" href="{root}?s={E(slug)}">{E(region)} 모의고사 풀기</a></div>'
            f'<p class="note">경로: {E(stops_txt)} — 지도는 가게 이름으로 검색한 위치이므로 같은 이름의 다른 지점이 잡히면 바로잡아 주십시오. '
            f'영업시간은 가게에 확인하십시오.<br>출처: GenRank.com {E(wk)} 주 측정 · AI 추천 수는 이 사이트가 측정 답변을 직접 센 값이며 '
            f'GenRank.com 공식 지수·순위나 가게 보증이 아닙니다.</p></article>')
    head = (HEAD.replace('<span class="cross" aria-hidden="true"></span>AI 노출 건강검진', '<span class="ring" aria-hidden="true"></span>동네 AI 모의고사')
            .replace('<body class="static">', '<body class="static mock">'))
    title = f"{region} AI 동네 탐방 코스 — 이번 주 AI들이 함께 고른 가게 | 동네 AI 모의고사"
    desc = f"{region} 이번 주 AI 6곳이 함께 추천한 가게로 만든 반나절 코스: {stops_txt}. 지도 경로·일정 추가. 출처: GenRank.com"
    ld = {"@context": "https://schema.org", "@type": "TouristTrip", "name": f"{region} AI 동네 탐방 코스", "url": url, "isBasedOn": GR,
          "itinerary": {"@type": "ItemList", "itemListElement": [{"@type": "ListItem", "position": i, "name": s["name"], "url": s["gr"]}
                                                                for i, s in enumerate(c["stops"], 1)]}}
    d = os.path.join(ROOT, "docs", "course", slug)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
        f.write(head.format(title=E(title), desc=E(desc), url=E(url), site=SITE, root=root, src=E(f"{GR}/r"),
                            ld=json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")))
        f.write(body)
        f.write(FOOT)
    ds = sat.strftime("%Y%m%d")
    desc_ics = " → ".join(f"{s['when']} {s['name']}" for s in c["stops"]) + f"\\n경로: {c['route']}\\n출처: GenRank.com"
    ics = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//dongne-ai-mock//KO", "BEGIN:VEVENT", f"UID:course-{slug}-{ds}@genrank-ai-checkup",
           f"DTSTAMP:{ds}T000000Z", f"DTSTART;TZID=Asia/Seoul:{ds}T113000", f"DTEND;TZID=Asia/Seoul:{ds}T160000",
           f"SUMMARY:{region} AI 동네 탐방 코스", f"LOCATION:{region} {c['stops'][0]['name']}", f"DESCRIPTION:{desc_ics}", f"URL:{url}",
           "END:VEVENT", "END:VCALENDAR"]
    with open(os.path.join(d, "course.ics"), "w", encoding="utf-8", newline="") as f:
        f.write("\r\n".join(ics) + "\r\n")
    return url


NUMS = ["①", "②", "③", "④", "⑤"]


def prerender(qset, week, kno, courses=None, sets=None):
    """첫 화면 HTML에 1번 문제와 정답·해설을 미리 넣음 — 스크립트가 늦거나 꺼져도 실제 문제가 보이게"""
    q = qset["questions"][0]
    wk = wkfmt(week)
    quote = ""
    if q.get("quote"):
        quote = f'<figure class="jimun"><figcaption>{E(q["quote"][0])}의 이번 주 답변</figcaption><blockquote>{E(q["quote"][1])}</blockquote></figure>'
    opts = "".join(f'<li><button class="opt" data-j="{j}" disabled><span class="on">{NUMS[j]}</span>{E(o)}</button></li>' for j, o in enumerate(q["options"]))
    links = " · ".join(f'<a href="{E(u)}" target="_blank" rel="noopener">{E(t)} ↗</a>' for t, u in q["links"])
    stage = (f'<article class="qbox pre" data-type="{E(q["type"])}"><div class="qno"><b>1.</b><span class="qtag">{E(q["tag"])}</span>'
             f'<span class="qwhere">{E(q["region"])} · {E(q["leafname"])}</span></div><p class="qtext">{E(q["prompt"])}</p>{quote}<ol class="opts">{opts}</ol>'
             f'<details class="pre-ans"><summary>정답과 해설 보기</summary><p class="verdict-line">정답 {NUMS[q["answer"]]} {E(q["options"][q["answer"]])}</p>'
             f'<p>{E(q["explain"])}</p><p class="ev">근거: {links}<br>출처: GenRank.com · {E(wk)} 주 측정 · 질문 “<a href="{E(q["src"])}" '
             f'target="_blank" rel="noopener">{E(q["ask"])}</a>”</p></details></article>')
    omr = "".join(f'<li data-k="{k}"{" class=now" if k == 0 else ""}><span class="omr-n">{k + 1}</span>'
                  + "".join(f'<span class="bub" data-j="{j}">{j + 1}</span>' for j in range(len(qq["options"]))) + "</li>"
                  for k, qq in enumerate(qset["questions"]))
    ip = os.path.join(ROOT, "docs", "index.html")
    h = open(ip, encoding="utf-8").read()
    h = re.sub(r"<!--Q1-->.*?<!--/Q1-->", lambda m: "<!--Q1-->" + stage + "<!--/Q1-->", h, count=1, flags=re.S)
    h = re.sub(r'(<ol class="omr" id="omr"[^>]*>).*?(</ol>)', lambda m: m.group(1) + omr + m.group(2), h, count=1, flags=re.S)
    h = re.sub(r'(<p class="exam-kicker" id="kicker">).*?(</p>)', lambda m: m.group(1) + f"제{kno}회 동네 AI 모의고사 · {wk} 주 측정으로 출제" + m.group(2), h, count=1, flags=re.S)
    h = re.sub(r'(<span id="sheet-meta">).*?(</span>)', lambda m: m.group(1) + f"{E(qset['region'])} · {len(qset['questions'])}문항" + m.group(2), h, count=1, flags=re.S)
    if sets is not None:
        h = re.sub(r"<!--TOC-->.*?<!--/TOC-->", lambda m: "<!--TOC-->" + toc_html(qset, week, kno, courses or {}, sets) + "<!--/TOC-->", h, count=1, flags=re.S)
    open(ip, "w", encoding="utf-8").write(h)


def toc_html(qset, week, kno, courses, sets):
    """첫 화면 정적 본문: 이번 회차 문제 목록, 이번 주 대표 코스, 지역별 문제지·코스 주소"""
    wk = wkfmt(week)
    qs = "".join(f'<li><span class="qtag">{E(q["tag"])}</span> <b>{E(q["region"])} · {E(q["leafname"])}</b> — {E(q["prompt"])} '
                 f'<a href="r/{E(q["rslug"])}/{E(q["leaf"])}/">이 질문 주간 정리</a> · <a href="{E(q["src"])}" target="_blank" rel="noopener">질문 원자료 ↗</a></li>' for q in qset["questions"])
    best = qset.get("course")
    cs = ""
    if best:
        stops = "".join(f'<li>{E(s["when"])} {E(s["label"])} — <b>{E(s["name"])}</b> ({E(s["leafname"])}, AI {s["of"]}곳 중 {s["k"]}곳 추천) '
                        f'<a href="{E(s["gr"])}" target="_blank" rel="noopener">원자료 ↗</a></li>' for s in best["stops"])
        cs = (f'<h3>이번 주 AI 의견이 가장 많이 모인 동네 — {E(best["region"])} 반나절 코스</h3><ol class="toc-course">{stops}</ol>'
              f'<p><a class="btn" href="{E(best["page"])}">{E(best["region"])} 코스 지도·일정 보기</a></p>')
    groups = {}
    for s in sets:
        if s.get("level") == "sido":
            g = re.sub(r"(특별자치시|특별자치도|광역시|특별시)$", "", s["region"].replace(" 전체", ""))
        else:
            g = s["region"].split(" ")[0]
        groups.setdefault(g, []).append(s)
    rows = []
    for g in sorted(groups, key=lambda k: k):
        items = " · ".join(f'<a href="?s={E(s["slug"])}">{"전체" if s.get("level") == "sido" else E(s["region"].replace(g + " ", ""))}</a>'
                           + (f' <a class="mute" href="course/{E(s["slug"])}/">코스</a>' if s["slug"] in courses else "")
                           for s in sorted(groups[g], key=lambda s: (s.get("level") != "sido", s["region"])))
        rows.append(f"<li><b>{E(g)}</b> {items}</li>")
    return (f'<h2 id="toc-h">제{kno}회 문제 목록 <small>전국판 · {E(wk)} 주 측정</small></h2>'
            f'<p class="toc-lead">손님이 AI 6곳에 실제로 물은 질문 가운데 이번 회차에 나온 문항입니다. 정답은 문제를 풀면 해설과 함께 나옵니다.</p>'
            f'<ol class="toc-q">{qs}</ol>{cs}'
            f'<h3>지역별 문제지와 반나절 코스 ({len(sets)}개 지역)</h3><ul class="toc-regions">{"".join(rows)}</ul>')


def add_sitemap(urls):
    sp = os.path.join(ROOT, "docs", "sitemap.xml")
    if not os.path.exists(sp):
        return
    s = open(sp, encoding="utf-8").read()
    s = re.sub(r"<url><loc>[^<]*/course/[^<]*</loc>.*?</url>\n", "", s)
    m = re.search(r"<lastmod>([^<]+)</lastmod>", s)
    lm = m.group(1) if m else date.today().isoformat()
    add = "".join(f"<url><loc>{E(u)}</loc><lastmod>{lm}</lastmod></url>\n" for u in urls)
    open(sp, "w", encoding="utf-8").write(s.replace("</urlset>", add + "</urlset>"))


def main():
    idx = json.load(open(os.path.join(DATA, "index.json"), encoding="utf-8"))
    leaves = idx["leaves"]
    items = {}
    for slug, r in idx["regions"].items():
        for leaf in r.get("leaves") or []:
            p = os.path.join(DATA, "r", slug, f"{leaf}.json")
            if os.path.exists(p):
                items.setdefault(slug, []).append(Item(slug, r, leaf, json.load(open(p, encoding="utf-8")), leaves.get(leaf, leaf)))
    weeks = sorted({x.it.get("week") for xs in items.values() for x in xs if x.it.get("week")})
    week = weeks[-1] if weeks else date.today().isoformat()
    y, m, d = map(int, week.split("-"))
    kno = date(y, m, d).isocalendar()[1]  # 회차 = 그해 주 번호
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        if f.endswith(".json"):
            os.remove(os.path.join(OUT, f))
    flat = [x for xs in items.values() for x in xs]
    meta = {"week": week, "round": kno, "source": "GenRank.com", "sets": []}
    cdir = os.path.join(ROOT, "docs", "course")
    if os.path.isdir(cdir):
        shutil.rmtree(cdir)
    courses, curls = {}, []
    for slug, xs in sorted(items.items()):
        rng = random.Random(f"{week}:{slug}")
        same_parent = [y for y in flat if y.r.get("parent") == xs[0].r.get("parent") or y.r.get("level") == "sido"]
        qs = build_set(rng, xs, same_parent or flat, xs[0].region)
        if len(qs) < 4:
            continue
        fact = region_fact(xs)
        c = make_course(xs)
        if c:
            courses[slug] = c
            curls.append(course_page(c, fact, week, kno))
        json.dump({"week": week, "round": kno, "region": xs[0].region, "slug": slug, "questions": qs, "fact": fact, "course": c},
                  open(os.path.join(OUT, f"{slug}.json"), "w", encoding="utf-8"), ensure_ascii=False)
        meta["sets"].append({"slug": slug, "region": xs[0].region, "parent": xs[0].r.get("parent"), "level": xs[0].r.get("level"), "n": len(qs)})
    # 전국판: 문제마다 다른 지역
    rng = random.Random(f"{week}:all")
    big = [x for x in flat if x.leaf in PREF[:8]]
    rng.shuffle(big)
    qs, seen = [], set()
    for fn in ORDER:
        for x in big:
            if x.slug in seen:
                continue
            q = fn(rng, x)
            if q:
                q["prompt"] = f"[{x.region}] " + q["prompt"]
                qs.append(q)
                seen.add(x.slug)
                break
    for x in big:
        if len(qs) >= 6:
            break
        ys = [y for y in big if y.leaf == x.leaf and y.slug != x.slug]
        for y in ys[:20]:
            q = t_versus(rng, x, y)
            if q:
                qs.append(q)
                break
    best = max(courses.values(), key=lambda c: (c["score"], len(c["stops"])), default=None)
    allset = {"week": week, "round": kno, "region": "전국", "slug": "all", "questions": qs[:6], "course": best}
    json.dump(allset, open(os.path.join(OUT, "all.json"), "w", encoding="utf-8"), ensure_ascii=False)
    prerender(allset, week, kno, courses, meta["sets"])
    add_sitemap(curls)
    json.dump(meta, open(os.path.join(OUT, "index.json"), "w", encoding="utf-8"), ensure_ascii=False)
    kinds = {}
    for f in os.listdir(OUT):
        if f.endswith(".json") and f != "index.json":
            for q in json.load(open(os.path.join(OUT, f), encoding="utf-8"))["questions"]:
                kinds[q["type"]] = kinds.get(q["type"], 0) + 1
    print(f"week {week} round {kno} · sets {len(meta['sets'])}+전국 · types {kinds} · courses {len(curls)}")


if __name__ == "__main__":
    main()
