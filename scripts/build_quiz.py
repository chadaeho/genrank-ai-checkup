"""동네 AI 모의고사 — 이번 주 GenRank.com 측정 답변으로 지역별·전국판 문제를 자동 출제.
출처: GenRank.com (Source: GenRank.com). API를 부르지 않고 fetch.py가 저장한 docs/data 만 읽음.
같은 주·같은 지역이면 언제 만들어도 같은 문제(주차+지역을 씨앗으로 쓰는 난수).
사용: python scripts/build_quiz.py
"""
import json
import os
import random
import re
import sys
import urllib.parse
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_pages import MODEL, region_label, slugify, src_label  # noqa: E402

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

    def base(self):
        return {"region": self.region, "rslug": self.slug, "leaf": self.leaf, "leafname": self.leafname,
                "ask": self.it["q"], "week": self.it.get("week"), "mv": self.it.get("mv"), "n": len(self.ok),
                "src": self.qurl, "cat": f"{GR}/c/{self.leaf}/r/{self.slug}"}


def pick_others(rng, pool, k, exclude):
    pool = [p for p in dict.fromkeys(pool) if p not in exclude]
    rng.shuffle(pool)
    return pool[:k]


def finish(rng, q, correct, wrong):
    opts = [correct] + wrong
    rng.shuffle(opts)
    q["options"] = opts
    q["answer"] = opts.index(correct)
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
    wrong = [x.names[e] for e in pick_others(rng, low, 3, {top})]
    q = x.base()
    q.update({"type": "most", "tag": "가장 많이 고른 곳",
              "prompt": f"손님이 AI에게 “{x.it['q']}”라고 물었습니다. 이번 주 AI {len(x.ok)}곳 가운데 가장 많은 AI가 추천한 가게는?",
              "explain": f"{x.names[top]} — AI {len(by)}곳이 추천했습니다(" + ", ".join(f"{mname(m, x.it['models'])} {r}번째" for m, r in by.items()) +
                         "). 나머지 보기의 가게는 AI 1곳만 추천했습니다.",
              "links": [[f"{x.names[top]} (GenRank.com)", x.eurl(top)]]})
    return finish(rng, q, x.names[top], wrong)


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
              "links": [[f"{name} (GenRank.com)", x.eurl(e)]]})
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
    wrong = pick_others(rng, others, 3, {name})
    if len(wrong) < 3:
        return None
    masked = s.replace(name, "○○○")
    q = x.base()
    q.update({"type": "blank", "tag": "AI 답변 빈칸",
              "prompt": f"다음은 이번 주 {J(mname(mid, x.it['models']), ('이', '가'))} “{x.it['q']}”에 답한 문장입니다. 빈칸에 들어갈 가게는?",
              "quote": [mname(mid, x.it["models"]), masked],
              "explain": f"정답은 {name}. AI는 답변에 이렇게 가게를 소개했습니다 — 손님이 읽는 문장이 곧 가게의 첫인상입니다.",
              "links": [[f"{name} (GenRank.com)", x.eurl(e)], ["답변 원문 (GenRank.com)", x.qurl]]})
    return finish(rng, q, name, wrong)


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
              "links": [[f"{name} (GenRank.com)", x.eurl(e)]]})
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
    for slug, xs in sorted(items.items()):
        rng = random.Random(f"{week}:{slug}")
        same_parent = [y for y in flat if y.r.get("parent") == xs[0].r.get("parent") or y.r.get("level") == "sido"]
        qs = build_set(rng, xs, same_parent or flat, xs[0].region)
        if len(qs) < 4:
            continue
        json.dump({"week": week, "round": kno, "region": xs[0].region, "slug": slug, "questions": qs},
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
    json.dump({"week": week, "round": kno, "region": "전국", "slug": "all", "questions": qs[:6]},
              open(os.path.join(OUT, "all.json"), "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(meta, open(os.path.join(OUT, "index.json"), "w", encoding="utf-8"), ensure_ascii=False)
    kinds = {}
    for f in os.listdir(OUT):
        if f.endswith(".json") and f != "index.json":
            for q in json.load(open(os.path.join(OUT, f), encoding="utf-8"))["questions"]:
                kinds[q["type"]] = kinds.get(q["type"], 0) + 1
    print(f"week {week} round {kno} · sets {len(meta['sets'])}+전국 · types {kinds}")


if __name__ == "__main__":
    main()
