#!/usr/bin/env python3
"""GenRank.com API -> 정적 JSON 캐시 생성기 (Source: GenRank.com)

- API 키는 환경변수 GENRANK_API_KEY 에서만 읽음(저장소·화면에 남기지 않음)
- /models, /methodology : 측정 AI 표면·가중치·방법론 버전을 화면 표기용으로 저장
- /regions              : 지역별로 측정되는 업종 목록
- /questions/results    : 지역마다 업종 질문을 한 번에 일괄 조회(최대 50개)
- 증분 수집: 응답의 측정 시각(measured_at) 기준으로 updated_since 를 보냄
  · 오래된(stale) 응답이면 기준 시각을 올리지 않음
  · 파일이 없는 업종은 기준 시각 없이 따로 받음
- 일일·월간 남은 한도가 여유분 아래면 멈추고 다음 실행에서 이어 받음
- 지역 하나가 실패해도 기록만 남기고 다음 지역으로 진행, 지역마다 index 저장
- 화면에 필요한 필드만 저장(인용은 도메인·유형만, 소견은 가게 이름이 그대로 나온 문장만)
"""
import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

BASE = "https://www.genrank.com/api/v2"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "docs", "data")
LEAVES = json.load(open(os.path.join(ROOT, "scripts", "leaves.json"), encoding="utf-8"))
RESERVE = int(os.environ.get("GENRANK_RESERVE", "20"))
MONTH_RESERVE = int(os.environ.get("GENRANK_MONTH_RESERVE", "100"))
ONLY = [s for s in os.environ.get("GENRANK_ONLY", "").split(",") if s]
KEY = os.environ.get("GENRANK_API_KEY", "").strip()

quota = {"day": None, "month": None}


class QuotaExceeded(Exception):
    pass


def get(path, params):
    """GET 요청 → (본문, 응답 헤더). 429/503·네트워크 오류는 재시도, 한도 소진은 예외."""
    url = f"{BASE}{path}?{urllib.parse.urlencode(params)}"
    last = None
    for attempt in range(4):
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {KEY}",
            "User-Agent": "genrank-ai-checkup/2.0 (+https://github.com/chadaeho/genrank-ai-checkup)",
        })
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                h = r.headers
                if h.get("X-Quota-Remaining") is not None:
                    quota["day"] = int(h["X-Quota-Remaining"])
                if h.get("X-Quota-Month-Remaining") is not None:
                    quota["month"] = int(h["X-Quota-Month-Remaining"])
                return json.load(r), h
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:300]
            if e.code == 429 and "QUOTA" in body:
                raise QuotaExceeded(body)
            if e.code in (429, 500, 503):
                wait = int(e.headers.get("Retry-After", "10") or 10)
                print(f"  {e.code} — {wait}초 뒤 재시도")
                time.sleep(min(wait, 120))
                last = e
                continue
            raise RuntimeError(f"HTTP {e.code} {path}: {body}")
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, json.JSONDecodeError) as e:
            print(f"  네트워크 오류({type(e).__name__}) — 재시도 {attempt + 1}")
            time.sleep(5 * (attempt + 1))
            last = e
    raise RuntimeError(f"재시도 실패 {path}: {last}")


MD = re.compile(r"\[(.*?)\]\(.*?\)|[*_#>`]")


def clean(s):
    s = MD.sub(lambda m: m.group(1) or "", s)
    return re.sub(r"\s+", " ", s).strip(" -·•:")


def snippets(text, names):
    """답변 원문에서 가게 이름 전체가 그대로 나온 줄만 뽑음. 같은 줄이 여러 가게에 걸리면 버림."""
    if not text:
        return {}
    lines = [clean(l) for l in text.splitlines()]
    lines = [l for l in lines if l]
    found = {}
    for eid, name in names.items():
        if len(name) < 2:
            continue
        for l in lines:
            if name in l:
                found[eid] = l
                break
    count = {}
    for l in found.values():
        count[l] = count.get(l, 0) + 1
    out = {}
    for eid, l in found.items():
        if count[l] > 1:  # 여러 가게를 한 줄에 나열한 문장 — 귀속 불가
            continue
        if len(clean(l.replace(names[eid], ""))) < 8:  # 이름만 있는 줄
            continue
        out[eid] = l[:140] + ("…" if len(l) > 140 else "")
    return out


def compact(res):
    """한 질문(업종 × 지역) 결과를 화면에 필요한 만큼만 줄임."""
    q = res["question"]
    names = {e["id"]: e["name"] for e in res.get("entities", [])}
    slugs = {e["id"]: e["slug"] for e in res.get("entities", []) if e.get("slug")}  # GenRank.com 가게 페이지 주소용
    models = [{"id": m["model_id"], "name": m["name"], "w": m["weight"]} for m in res.get("models", [])]
    resp, measured = {}, []
    for r in res.get("responses", []):
        if r.get("measured_at"):
            measured.append(r["measured_at"])
        if r.get("status") != "ok":
            resp[r["model_id"]] = {"ok": False}
            continue
        ents = [e for e in r.get("entities", []) if e.get("role") == "answer"]
        resp[r["model_id"]] = {
            "ok": True,
            "top": [[e["id"], e["rank"]] for e in ents],
            "say": snippets(r.get("response_text", ""), {e["id"]: e["name"] for e in ents}),
            "cite": [[c.get("domain"), c.get("type")] for c in r.get("citations", [])],
        }
    cells, trials = {}, {}
    for c in res.get("cells_4w", {}).get("cells", []):
        trials[c["model_id"]] = max(trials.get(c["model_id"], 0), c.get("trials", 0))
        if c.get("mentions"):
            cells.setdefault(c["entity_id"], {})[c["model_id"]] = [
                c["trials"], c["mentions"], round(c["mean_rank"], 1) if c.get("mean_rank") else None]
    return {
        "q": q["text"], "slug": q["slug"], "week": res.get("week_start"),
        "mv": res.get("methodology_version"), "measured": max(measured) if measured else None,
        "from_week": res.get("cells_4w", {}).get("from_week"),
        "models": models, "trials": trials, "resp": resp, "cells": cells, "names": names, "slugs": slugs,
    }


def save(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


budget = {"cap": None, "start_day": None}


def days_left_in_month(now=None):
    """오늘을 포함해 이번 달(UTC)에 남은 날 수."""
    now = now or datetime.now(timezone.utc)
    nxt = (now.replace(day=28) + timedelta(days=4)).replace(day=1)
    return max((nxt.date() - now.date()).days, 1)


def plan_budget(day_left, month_left, days_left):
    """이번 실행에서 쓸 양 = 월 남은 한도 ÷ 남은 날 수(일 한도 이내).
    12월 하순처럼 월 한도가 넉넉하면 하루에 많이 받아 빈 지역을 빨리 채우고,
    월초에는 하루 300여 건씩 나눠 써서 월말까지 매일 갱신이 이어지게 함."""
    override = os.environ.get("GENRANK_DAILY_BUDGET")
    caps = []
    if override:
        caps.append(int(override))
    if month_left is not None:
        caps.append((month_left - MONTH_RESERVE) // days_left)
    if day_left is not None:
        caps.append(day_left - RESERVE)
    return max(0, min(caps)) if caps else None


def low_quota(need):
    # 사용량은 일 카운터로 셈(월 카운터는 늦게 반영되는 경우가 있어 실제 사용량보다 적게 보임)
    if budget["cap"] is not None and quota["day"] is not None and budget["start_day"] is not None:
        used = budget["start_day"] - quota["day"]
        if used + need > budget["cap"]:
            return f"오늘 예산 {budget['cap']}건 중 {used}건 사용"
    if quota["day"] is not None and quota["day"] - need < RESERVE:
        return f"일일 남은 한도 {quota['day']}"
    if quota["month"] is not None and quota["month"] - need < MONTH_RESERVE:
        return f"월간 남은 한도 {quota['month']}"
    return None


def fetch_region(g, keys, index, parents):
    rdir = os.path.join(DATA, "r", g["slug"])
    os.makedirs(rdir, exist_ok=True)
    items = {}
    for k in keys:
        fp = os.path.join(rdir, f"{k}.json")
        if os.path.exists(fp):
            items[k] = json.load(open(fp, encoding="utf-8"))
    prev = index["regions"].get(g["slug"], {})
    since = prev.get("since")
    missing = [k for k in keys if k not in items]
    have = [k for k in keys if k in items]
    batches = []
    if missing:
        batches.append((missing, None))
    if have:
        batches.append((have, since))
    parent = parents.get(g.get("parent_id"))
    got, unchanged, stale = 0, 0, False
    measured = [since] if since else []
    for ks, sn in batches:
        why = low_quota(len(ks))
        if why:
            raise QuotaExceeded(why)
        params = {"language": "ko", "region_id": g["id"], "slugs": ",".join(f"{k}--{g['slug']}" for k in ks)}
        if sn:
            params["updated_since"] = sn
        out, h = get("/questions/results", params)
        stale = stale or bool(h.get("X-GenRank-Stale"))
        unchanged += len(out.get("unchanged", []))
        for res in out.get("results", []):
            leaf = res["question"]["slug"].split("--")[0]
            if leaf not in LEAVES:
                continue
            item = compact(res)
            item.update({"region": g["name_ko"], "parent": parent["name_ko"] if parent else None,
                         "leaf": leaf, "source": "GenRank.com"})
            items[leaf] = item
            save(os.path.join(rdir, f"{leaf}.json"), item)
            if item["measured"]:
                measured.append(item["measured"])
            got += 1
        time.sleep(3.5)  # 분당 20건 이하
    # 다음 증분 기준: 가장 늦은 측정 시각 하루 전(경계 누락 방지). 오래된 응답이면 올리지 않음
    new_since = since
    if measured and not stale:
        t = max(datetime.fromisoformat(m.replace("Z", "+00:00")) for m in measured)
        cand = (t - timedelta(days=1)).astimezone(timezone.utc).isoformat(timespec="seconds")
        new_since = max(cand, since or "")
    save(os.path.join(rdir, "names.json"), {k: sorted(set(v["names"].values())) for k, v in items.items()})
    weeks = sorted({v["week"] for v in items.values() if v.get("week")})
    index["regions"][g["slug"]] = {
        "name": g["name_ko"], "parent": parent["name_ko"] if parent else None,
        "level": g["level"], "aliases": g.get("aliases", []), "leaves": sorted(items),
        "week": weeks[-1] if weeks else None, "since": new_since,
        "fetched": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    print(f"{g['slug']}: {got}건 갱신, 변화 없음 {unchanged}건, 남은 한도 일 {quota['day']} / 월 {quota['month']}" + (" (stale)" if stale else ""))


def main():
    if not KEY:
        print("GENRANK_API_KEY 가 없어 수집을 건너뜁니다.")
        return 0
    idx_path = os.path.join(DATA, "index.json")
    index = json.load(open(idx_path, encoding="utf-8")) if os.path.exists(idx_path) else {}
    index.setdefault("regions", {})
    index.update({"source": "GenRank.com", "leaves": LEAVES})
    try:
        models, _ = get("/models", {"language": "ko"})
        meth, _ = get("/methodology", {"language": "ko"})
        index["models"] = [{"id": m["model_id"], "name": m["name"], "provider": m.get("provider"),
                            "w": m.get("weight")} for m in models.get("models", [])]
        index["methodology"] = meth.get("meta", {}).get("methodology_version") or meth.get("current", {}).get("version")
        regions, _ = get("/regions", {"language": "ko"})
    except QuotaExceeded as e:
        print("한도 소진:", e)
        return 0
    budget["start_day"] = quota["day"]
    budget["cap"] = plan_budget(quota["day"], quota["month"], days_left_in_month())
    print(f"남은 한도 일 {quota['day']} / 월 {quota['month']}, 이번 달 남은 {days_left_in_month()}일 → 오늘 예산 {budget['cap']}건")
    parents = {g["id"]: g for g in regions["regions"]}
    todo = []
    for g in regions["regions"]:
        keys = [l["key"] for l in g.get("leaves", []) if l["key"] in LEAVES]
        if keys and (not ONLY or g["slug"] in ONLY):
            todo.append((index["regions"].get(g["slug"], {}).get("fetched", ""), g, keys))
    todo.sort(key=lambda t: t[0])  # 오래된 지역부터
    failed = []
    for _, g, keys in todo:
        try:
            fetch_region(g, keys, index, parents)
        except QuotaExceeded as e:
            print("여기서 멈춤 —", e)
            break
        except Exception as e:  # 한 지역 실패가 전체를 멈추지 않게
            print(f"{g['slug']}: 실패 — {e}")
            failed.append(g["slug"])
        finally:
            index["updated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            save(idx_path, index)
    if failed:
        print("실패 지역:", ", ".join(failed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
