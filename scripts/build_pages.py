"""정적 페이지 생성 — 지역·업종마다 따로 열리는 주소(첫 HTML에 내용), 첫 화면 '이번 주 소견', sitemap.
출처: GenRank.com (Source: GenRank.com). API를 부르지 않고 fetch.py가 저장한 docs/data 만 읽음.
사용: python scripts/build_pages.py
"""
import collections
import glob
import html
import json
import os
import re
import shutil
import urllib.parse
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
DATA = os.path.join(DOCS, "data")
SITE = "https://chadaeho.github.io/genrank-ai-checkup/"
GR = "https://www.genrank.com/ko-kr"

E = html.escape

MODEL = {
    "serpapi/naver-ai-overview": "네이버 AI 브리핑", "serpapi/naver-ai-mode": "네이버 AI 탭",
    "openai/gpt-6-luna": "ChatGPT", "anthropic/claude-haiku-5.5": "Claude",
    "google/gemini-3.5-flash-lite": "Gemini", "serpapi/google-ai-overview": "구글 AI 개요",
}
SRC = [
    (r"(^|\.)place\.naver\.com$|^map\.naver\.com$", "네이버 지도·플레이스"),
    (r"(^|\.)blog\.naver\.com$", "네이버 블로그"),
    (r"^cafe\.naver\.com$", "네이버 카페"),
    (r"naver\.com$", "네이버(기타)"),
    (r"daangn\.com$", "당근"),
    (r"instagram\.com$", "인스타그램"),
    (r"youtube\.com$|youtu\.be$", "유튜브"),
    (r"^pf\.kakao\.com$|kakao\.com$|^place\.map\.kakao|daum\.net$", "카카오맵·카카오 채널"),
    (r"diningcode\.com$|siksinhot\.com$|mangoplate\.com$|catchtable|tabling", "맛집 정보 사이트"),
    (r"google\.com$|goo\.gl$", "구글(지도 등)"),
    (r"\.go\.kr$|\.or\.kr$", "공공기관·지자체"),
    (r"tistory\.com$|brunch\.co\.kr$|velog\.io$", "개인 블로그"),
    (r"genrank\.com$", "GenRank.com"),
]
TYPE = {"directory": "업종 정보·예약 사이트", "media": "언론 기사", "community": "온라인 커뮤니티"}


def src_label(domain, typ):
    d = re.sub(r"^(www|m)\.", "", domain or "")
    for pat, label in SRC:
        if re.search(pat, d):
            return label
    return TYPE.get(typ, "기타 웹사이트")


def slugify(name):
    return re.sub(r"-+", "-", re.sub(r"[^0-9a-z\uac00-\ud7a3\u3131-\u318e]+", "-", name.lower())).strip("-")


def ent_url(it, eid, name, region):
    s = (it.get("slugs") or {}).get(eid) or f"{slugify(name)}-{region}"
    return f"{GR}/e/{urllib.parse.quote(s)}"


def fmt(d):
    try:
        y, m, dd = str(d)[:10].split("-")
        return f"{y}. {int(m)}. {int(dd)}."
    except ValueError:
        return str(d)


SIDO_SHORT = {"경기도": "경기", "강원도": "강원", "강원특별자치도": "강원", "충청북도": "충북", "충청남도": "충남",
              "전라북도": "전북", "전북특별자치도": "전북", "전라남도": "전남", "경상북도": "경북", "경상남도": "경남",
              "제주특별자치도": "제주"}


def short_sido(p):
    return SIDO_SHORT.get(p) or re.sub(r"(특별자치시|특별자치도|특별시|광역시)$", "", p or "")


def region_label(r):
    if r.get("level") == "sido":
        return r["name"]
    return f"{short_sido(r.get('parent'))} {r['name']}".strip()


def analyse(it):
    ok = [m for m in it["models"] if (it["resp"].get(m["id"]) or {}).get("ok")]
    ents = {}
    for m in ok:
        for eid, rank in it["resp"][m["id"]]["top"]:
            e = ents.setdefault(eid, {"id": eid, "name": it["names"].get(eid, ""), "by": {}, "m4": 0})
            e["by"][m["id"]] = rank
    okids = {m["id"] for m in ok}
    for eid, per in (it.get("cells") or {}).items():
        e = ents.setdefault(eid, {"id": eid, "name": it["names"].get(eid, ""), "by": {}, "m4": 0})
        e["m4"] += sum(c[1] for mid, c in per.items() if mid in okids)
    lst = [e for e in ents.values() if e["name"]]
    lst.sort(key=lambda e: (-len(e["by"]), -e["m4"], min(e["by"].values()) if e["by"] else 99))
    cites = {}
    for m in ok:
        seen = set()
        for dom, typ in it["resp"][m["id"]].get("cite") or []:
            lb = src_label(dom, typ)
            if lb in seen:
                continue
            seen.add(lb)
            c = cites.setdefault(lb, {"label": lb, "n": 0, "models": []})
            c["n"] += 1
            c["models"].append(MODEL.get(m["id"], m["name"]))
    cl = sorted(cites.values(), key=lambda c: (c["label"] == "기타 웹사이트", -c["n"]))
    return ok, lst, cl


HEAD = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{url}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:type" content="article">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{site}og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Ccircle cx='32' cy='32' r='28' fill='%23c8102e'/%3E%3Cpath d='M28 14h8v14h14v8H36v14h-8V36H14v-8h14z' fill='%23fff'/%3E%3C/svg%3E">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Serif+KR:wght@600;900&display=swap">
<link rel="stylesheet" href="{root}style.css">
<script type="application/ld+json">{ld}</script>
</head>
<body class="static">
<header class="top">
  <a class="brand" href="{root}"><span class="cross" aria-hidden="true"></span>AI 노출 건강검진</a>
  <span class="top-src">출처: <a href="{src}" target="_blank" rel="noopener">GenRank.com</a></span>
</header>
<main>
"""

FOOT = """</main>
<footer class="foot">
  <p><b>출처: GenRank.com (Source: GenRank.com)</b> — AI 추천 답변 주간 측정 데이터(API v2). 이 사이트의 판정·정리는 그 측정값을 그대로 세어 쓴 자체 안내이며 GenRank.com의 공식 지수·순위나 보증이 아닙니다.</p>
  <p>GenRank.com 개발·영상 공모전 2027 출품작 · <a href="https://github.com/chadaeho/genrank-ai-checkup">소스 코드</a></p>
</footer>
</body>
</html>
"""


def page(path, *, title, desc, url, root, src, body, ld):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(HEAD.format(title=E(title), desc=E(desc), url=E(url), site=SITE, root=root, src=E(src),
                            ld=json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")))
        f.write(body)
        f.write(FOOT)


def dots(k, n=6):
    return '<span class="dots" role="img" aria-label="AI {n}곳 중 {k}곳">{s}</span>'.format(
        n=n, k=k, s="".join("●" if i < k else '<span class="off">●</span>' for i in range(n)))


def leaf_page(idx, slug, r, leaf, it, siblings, others):
    ok, lst, cites = analyse(it)
    n = len(ok)
    region = region_label(r)
    leafname = idx["leaves"].get(leaf, leaf)
    q = it["q"]
    week = it.get("week")
    root = "../../../"
    url = f"{SITE}r/{slug}/{leaf}/"
    qurl = f"{GR}/q/{it['slug']}"
    curl = f"{GR}/c/{leaf}/r/{slug}"
    app = f"{root}check/?{urllib.parse.urlencode({'r': slug, 'c': leaf})}"
    shown = [e for e in lst if e["by"]][:15]
    one = sum(1 for e in lst if len(e["by"]) == 1)
    rec = sum(1 for e in lst if e["by"])
    all_n = [e for e in lst if n and len(e["by"]) == n]
    top = shown[0] if shown else None
    desc = (f"손님이 AI에게 “{q}”라고 물으면? {fmt(week)} 주 AI {n}곳이 꼽은 {region} {leafname} {rec}곳"
            + (f" — 가장 많은 AI가 꼽은 곳은 {top['name']}(AI {len(top['by'])}곳)" if top else "")
            + ". 출처: GenRank.com")
    h = [f'<nav class="crumbs"><a href="{root}r/">전체 지역</a> › <a href="../">{E(region)}</a> › {E(leafname)}</nav>']
    h.append(f'<article class="paper static-paper"><div class="doc-top"><span>{E(region)} · {E(leafname)}</span>'
             f'<span>측정 주차 {E(fmt(week))} · 방법론 v{E(str(it.get("mv")))}</span></div>')
    h.append(f'<h1 class="static-h1">{E(region)} {E(leafname)},<br>AI는 어디를 추천할까</h1>')
    h.append(f'<p class="lead">손님이 AI에게 <b>“{E(q)}”</b>라고 물었을 때 이번 주 AI {n}곳({E(" · ".join(MODEL.get(m["id"], m["name"]) for m in ok))})이 '
             f'답변에 올린 가게입니다. <a href="{E(qurl)}" target="_blank" rel="noopener">GenRank.com에서 이 질문 보기 ↗</a></p>')
    h.append(f'<p class="cta-row"><a class="btn-primary btn-link" href="{E(app)}">우리 가게 검진 받기</a>'
             f'<a class="btn" href="{root}?s={E(slug)}">{E(region)} 동네 AI 모의고사</a>'
             f'<a class="btn" href="{E(curl)}" target="_blank" rel="noopener">GenRank.com {E(leafname)} 지역 순위 ↗</a></p>')
    # 소견
    notes = []
    if rec:
        notes.append(f"이번 주 AI 답변에 오른 가게 {rec}곳 가운데 <b>{one}곳({round(one * 100 / rec)}%)은 AI 한 곳에만</b> 나왔습니다. 한 AI의 답만 보고 판단하면 안 되는 이유입니다.")
    if all_n:
        notes.append(f"AI {n}곳 모두가 꼽은 가게: " + ", ".join(E(e["name"]) for e in all_n[:5]) + ".")
    elif top:
        notes.append(f"AI {n}곳 모두가 꼽은 가게는 없습니다. 가장 많이 꼽힌 곳은 {E(top['name'])}(AI {len(top['by'])}곳)입니다.")
    if cites:
        c = cites[0]
        notes.append(f"이 질문에 답하며 가장 많은 AI가 인용한 자료는 <b>{E(c['label'])}</b>({c['n']}/{n}곳: {E(', '.join(c['models']))})입니다.")
    h.append('<section class="sec"><h2><span class="no">①</span>이번 주 소견</h2><ul class="notes">'
             + "".join(f"<li>{x}</li>" for x in notes) + "</ul></section>")
    # 가게 표
    h.append(f'<section class="sec"><h2><span class="no">②</span>이번 주 AI가 꼽은 가게<small>꼽은 AI가 많은 차례 · GenRank.com 공식 순위 아님</small></h2>')
    if shown:
        h.append('<table><thead><tr><th>가게 <small class="mute">(GenRank.com 가게 페이지)</small></th><th class="num">꼽은 AI</th><th class="hide-sm">어느 AI가</th><th class="num">최근 4주</th></tr></thead><tbody>')
        for e in shown:
            who = ", ".join(f"{MODEL.get(m, m)} {rk}번째" for m, rk in e["by"].items())
            h.append(f'<tr><td><a href="{E(ent_url(it, e["id"], e["name"], slug))}" target="_blank" rel="noopener">{E(e["name"])}</a></td>'
                     f'<td class="num">{dots(len(e["by"]), n)} {len(e["by"])}곳</td><td class="hide-sm small">{E(who)}</td><td class="num">{e["m4"]}번</td></tr>')
        h.append("</tbody></table>")
    else:
        h.append('<div class="empty">이번 주 이 지역·업종은 AI가 꼽은 가게가 없습니다. 다음 주 측정을 기다려 주십시오.</div>')
    h.append(f'<p class="note">‘최근 4주’는 AI마다 매주 1번씩 물은 결과 중 추천된 횟수의 합입니다. 원자료: <a href="{E(qurl)}" target="_blank" rel="noopener">GenRank.com 질문 페이지</a></p></section>')
    # 인용
    h.append(f'<section class="sec"><h2><span class="no">③</span>AI가 참고한 자료<small>같은 질문에 답하며 인용한 출처 · AI {n}곳 기준</small></h2>')
    if cites:
        mx = max(c["n"] for c in cites) or 1
        for c in cites[:8]:
            h.append(f'<div class="src-row"><div class="nm">{E(c["label"])}<small>{E(", ".join(c["models"]))}</small></div>'
                     f'<div class="b"><span class="bar" style="width:{round(c["n"] * 100 / mx)}%"></span></div><div class="ct">{c["n"]} / {n}곳</div></div>')
    else:
        h.append('<div class="empty">이번 주 답변에 인용 자료가 없었습니다.</div>')
    h.append("</section>")
    # 다음 행동
    h.append(f'<section class="sec"><h2><span class="no">④</span>우리 가게는?</h2><p>가게 이름을 넣으면 AI별 결과, AI가 남긴 소견, 이번 주 인용 자료에 맞춘 처방전을 결과통보서로 받습니다.</p>'
             f'<p class="cta-row"><a class="btn-primary btn-link" href="{E(app)}">{E(region)} {E(leafname)} 검진 받기</a></p></section>')
    # 다른 업종·지역
    sib = [(lf, idx["leaves"].get(lf, lf)) for lf in siblings if lf != leaf]
    h.append('<section class="sec"><h2><span class="no">⑤</span>더 보기</h2>')
    h.append(f'<p class="links"><b>{E(region)} 다른 업종</b> ' + " · ".join(f'<a href="../{E(lf)}/">{E(nm)}</a>' for lf, nm in sib) + "</p>")
    if others:
        h.append(f'<p class="links"><b>다른 지역 {E(leafname)}</b> ' + " · ".join(f'<a href="../../{E(s)}/{E(leaf)}/">{E(lb)}</a>' for s, lb in others) + "</p>")
    h.append("</section>")
    h.append(f'<div class="doc-foot"><div><b>출처: GenRank.com (Source: GenRank.com)</b> — {E(fmt(week))} 주 측정, 방법론 v{E(str(it.get("mv")))}, '
             f'질문 “<a href="{E(qurl)}" target="_blank" rel="noopener">{E(q)}</a>”<br>'
             'GenRank.com은 한국 지수를 매주 새로 측정합니다. 이 페이지는 새 측정이 들어오면 자동으로 다시 만들어집니다.</div>'
             '<div class="sign">AI 노출 건강검진<small>측정 데이터 GenRank.com</small></div></div></article>')
    ld = {"@context": "https://schema.org", "@type": "Dataset", "name": f"{region} {leafname} AI 추천 답변 ({fmt(week)} 주)",
          "description": desc, "url": url, "isBasedOn": qurl, "creator": {"@type": "Organization", "name": "GenRank.com", "url": "https://www.genrank.com"},
          "temporalCoverage": week, "inLanguage": "ko"}
    page(os.path.join(DOCS, "r", slug, leaf, "index.html"), title=f"{region} {leafname} — AI는 어디를 추천할까 | AI 노출 건강검진",
         desc=desc, url=url, root=root, src=qurl, body="\n".join(h), ld=ld)
    return {"rec": rec, "top": top["name"] if top else None, "topn": len(top["by"]) if top else 0}


def region_page(idx, slug, r, rows):
    region = region_label(r)
    root = "../../"
    url = f"{SITE}r/{slug}/"
    h = [f'<nav class="crumbs"><a href="{root}r/">전체 지역</a> › {E(region)}</nav>',
         f'<article class="paper static-paper"><h1 class="static-h1">{E(region)}<br>업종별 AI 추천 검진</h1>',
         f'<p class="lead">{E(region)}에서 손님이 AI에게 업종별로 추천을 물었을 때, 이번 주 가장 많은 AI가 꼽은 가게입니다. '
         f'<a href="{E(GR)}/r" target="_blank" rel="noopener">GenRank.com 지역 목록 ↗</a></p>',
         '<table><thead><tr><th>업종</th><th class="num">AI가 꼽은 가게</th><th>가장 많은 AI가 꼽은 곳</th></tr></thead><tbody>']
    for leaf, nm, info in rows:
        h.append(f'<tr><td><a href="{E(leaf)}/">{E(nm)}</a></td><td class="num">{info["rec"]}곳</td>'
                 f'<td>{E(info["top"] or "—")}{f" <small class=mute>(AI {info["topn"]}곳)</small>" if info["top"] else ""}</td></tr>')
    h.append(f'</tbody></table><p class="cta-row"><a class="btn-primary btn-link" href="{root}check/?{urllib.parse.urlencode({"r": slug})}">{E(region)} 가게 검진 받기</a> <a class="btn" href="{root}?{urllib.parse.urlencode({"s": slug})}">{E(region)} 모의고사 풀기</a> <a class="btn" href="{root}course/{E(slug)}/">AI가 함께 고른 반나절 코스</a></p></article>')
    desc = f"{region} 카페·식당·미용실 등 {len(rows)}개 업종에서 AI가 추천하는 가게를 매주 정리합니다. 출처: GenRank.com"
    page(os.path.join(DOCS, "r", slug, "index.html"), title=f"{region} 업종별 AI 추천 검진 | AI 노출 건강검진", desc=desc, url=url,
         root=root, src=f"{GR}/r", body="\n".join(h), ld={"@context": "https://schema.org", "@type": "CollectionPage", "name": f"{region} 업종별 AI 추천", "url": url})


def regions_page(idx, regs):
    root = "../"
    url = f"{SITE}r/"
    groups = collections.OrderedDict()
    for slug, r in sorted(regs, key=lambda x: (x[1].get("parent") or x[1]["name"], x[1]["level"] != "sido", x[1]["name"])):
        groups.setdefault(r.get("parent") or r["name"], []).append((slug, r))
    h = ['<article class="paper static-paper"><h1 class="static-h1">지역별 AI 추천 검진</h1>',
         f'<p class="lead">GenRank.com이 매주 측정하는 {len(regs)}개 지역입니다. 지역을 고르면 업종별로 AI가 꼽은 가게를 볼 수 있습니다.</p>']
    for g, lst in groups.items():
        h.append(f'<p class="links"><b>{E(g)}</b> ' + " · ".join(f'<a href="{E(s)}/">{E(r["name"] + (" 전체" if r["level"] == "sido" else ""))}</a>' for s, r in lst) + "</p>")
    h.append("</article>")
    page(os.path.join(DOCS, "r", "index.html"), title="지역별 AI 추천 검진 | AI 노출 건강검진",
         desc=f"전국 {len(regs)}개 지역, 업종별로 AI가 추천하는 가게를 매주 정리합니다. 출처: GenRank.com", url=url, root=root,
         src=f"{GR}/r", body="\n".join(h), ld={"@context": "https://schema.org", "@type": "CollectionPage", "name": "지역별 AI 추천 검진", "url": url})


def findings(idx, items):
    """첫 화면 '이번 주 소견' — 모든 지역·업종 질문을 합쳐 세어 본 결과."""
    hist = collections.Counter()
    src_by = collections.defaultdict(collections.Counter)
    asked = collections.Counter()
    ex = {}
    for (slug, leaf), it in items.items():
        ok = [m["id"] for m in it["models"] if (it["resp"].get(m["id"]) or {}).get("ok")]
        by = collections.defaultdict(set)
        for m in ok:
            asked[m] += 1
            for eid, _ in it["resp"][m]["top"]:
                by[eid].add(m)
            for lb in {src_label(d, t) for d, t in it["resp"][m].get("cite") or []}:
                src_by[m][lb] += 1
        for s in by.values():
            hist[len(s)] += 1
        if slug == "seoul-gangnam" and leaf == "places-cafes":
            ex["q"] = (slug, leaf, it["q"], it["slug"])
    tot = sum(hist.values())
    weeks = sorted({it.get("week") for it in items.values() if it.get("week")})
    prefer = []
    for m in sorted(asked, key=lambda m: list(MODEL).index(m) if m in MODEL else 99):
        if not asked[m]:
            continue
        lb, c = next(((lb, c) for lb, c in src_by[m].most_common() if lb not in ("기타 웹사이트", "GenRank.com")), (None, 0))
        if lb:
            prefer.append({"model": MODEL.get(m, m), "src": lb, "pct": round(c * 100 / asked[m]), "n": asked[m]})
    return {"week": weeks[-1] if weeks else None, "questions": len(items), "recommended": tot,
            "one": hist.get(1, 0), "all6": hist.get(6, 0), "hist": [hist.get(k, 0) for k in range(1, 7)],
            "prefer": prefer, "example": ex.get("q")}


def findings_html(f):
    if not f["recommended"]:
        return '<p class="empty">이번 주 소견을 만들 측정 자료가 아직 없습니다.</p>'
    one = round(f["one"] * 100 / f["recommended"], 1)
    all6 = round(f["all6"] * 100 / f["recommended"], 2)
    rows = "".join(
        f'<li><b>{E(p["model"])}</b> → {E(p["src"])} <span class="mute">({p["pct"]}% 질문에서 인용)</span></li>' for p in f["prefer"])
    mx = max(f["hist"]) or 1
    bars = "".join(f'<div class="hrow"><span>AI {k}곳</span><span class="b"><span class="bar" style="width:{max(1, round(v * 100 / mx))}%"></span></span><span class="ct">{v:,}곳</span></div>'
                   for k, v in enumerate(f["hist"], 1))
    ex = ""
    if f.get("example"):
        s, lf, q, qs = f["example"]
        ex = f' 예: <a href="r/{E(s)}/{E(lf)}/">서울 강남구 카페</a> · <a href="{GR}/q/{E(qs)}" target="_blank" rel="noopener">GenRank.com 원자료 ↗</a>'
    return (f'<div class="finding"><h3>① AI 한 곳에만 나온 가게가 {one}%</h3>'
            f'<p>이번 주 전국 {f["questions"]:,}개 질문에서 AI가 꼽은 가게 {f["recommended"]:,}곳 가운데 <b>{f["one"]:,}곳({one}%)은 AI 한 곳의 답변에만</b> 나왔고, '
            f'AI 6곳 모두가 꼽은 가게는 <b>{f["all6"]:,}곳({all6}%)</b>뿐입니다. ChatGPT 하나만 물어보고 “우리 가게는 AI에 나온다/안 나온다”고 판단하면 틀리기 쉽습니다.{ex}</p>'
            f'<div class="hist" aria-label="가게를 꼽은 AI 수별 가게 수">{bars}</div></div>'
            f'<div class="finding"><h3>② AI마다 보는 자료가 다릅니다</h3><p>같은 질문에 답하며 각 AI가 가장 자주 인용한 자료입니다. 그래서 처방전은 우리 가게를 <b>빠뜨린 AI가 보는 자료</b>부터 고칩니다.</p>'
            f'<ul class="prefer">{rows}</ul></div>'
            f'<p class="note">출처: GenRank.com {E(fmt(f["week"]))} 주 측정 — 이 사이트가 지역·업종별 질문 결과를 모두 합쳐 직접 센 값이며 GenRank.com 공식 통계가 아닙니다.</p>')


def main():
    idx = json.load(open(os.path.join(DATA, "index.json"), encoding="utf-8"))
    regs = [(s, r) for s, r in idx["regions"].items() if r.get("leaves")]
    items = {}
    for slug, r in regs:
        for leaf in r["leaves"]:
            p = os.path.join(DATA, "r", slug, f"{leaf}.json")
            if os.path.exists(p):
                items[(slug, leaf)] = json.load(open(p, encoding="utf-8"))
    out = os.path.join(DOCS, "r")
    if os.path.isdir(out):
        shutil.rmtree(out)
    by_leaf = collections.defaultdict(list)
    for slug, r in regs:
        for leaf in r["leaves"]:
            by_leaf[leaf].append((slug, region_label(r)))
    urls = [SITE, f"{SITE}check/", f"{SITE}r/"]
    for slug, r in regs:
        rows = []
        for leaf in r["leaves"]:
            it = items.get((slug, leaf))
            if not it:
                continue
            others = [(s, lb) for s, lb in by_leaf[leaf] if s != slug][:40]
            info = leaf_page(idx, slug, r, leaf, it, r["leaves"], others)
            rows.append((leaf, idx["leaves"].get(leaf, leaf), info))
            urls.append(f"{SITE}r/{slug}/{leaf}/")
        region_page(idx, slug, r, rows)
        urls.append(f"{SITE}r/{slug}/")
    regions_page(idx, regs)
    f = findings(idx, items)
    with open(os.path.join(DATA, "facts.json"), "w", encoding="utf-8") as fp:
        json.dump(f, fp, ensure_ascii=False)
    # 첫 화면 HTML에 소견을 직접 넣음(스크립트 없이도 보이게)
    ip = os.path.join(DOCS, "index.html")
    s = open(ip, encoding="utf-8").read()
    s = re.sub(r"<!--FINDINGS-->.*?<!--/FINDINGS-->", lambda _: "<!--FINDINGS-->" + findings_html(f) + "<!--/FINDINGS-->", s, flags=re.S)
    open(ip, "w", encoding="utf-8").write(s)
    today = datetime.now(timezone.utc).date().isoformat()
    with open(os.path.join(DOCS, "sitemap.xml"), "w", encoding="utf-8") as fp:
        fp.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        for u in urls:
            fp.write(f"<url><loc>{E(u)}</loc><lastmod>{today}</lastmod></url>\n")
        fp.write("</urlset>\n")
    with open(os.path.join(DOCS, "robots.txt"), "w", encoding="utf-8") as fp:
        fp.write(f"User-agent: *\nAllow: /\nSitemap: {SITE}sitemap.xml\n")
    print(f"pages {len(urls)} · questions {f['questions']} · one-AI {f['one']}/{f['recommended']}")


if __name__ == "__main__":
    main()
