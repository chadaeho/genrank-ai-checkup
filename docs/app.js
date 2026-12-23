/* AI 노출 건강검진 v2 — 출처: GenRank.com (Source: GenRank.com)
 * 데이터: GitHub Actions가 GenRank.com API에서 받아 data/ 에 캐싱한 정적 JSON. 브라우저는 API 키를 다루지 않음.
 * 판정·처방은 GenRank.com 측정값(추천한 AI 수, 최근 4주 추천 횟수)을 그대로 세어 이 서비스가 정한 안내이며,
 * GenRank.com의 점수를 다시 가중하거나 새 순위를 만들지 않음.
 */
(() => {
  "use strict";

  const $ = (s, el = document) => el.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const norm = (s) => String(s || "").toLowerCase().normalize("NFC").replace(/[\s·\-_.,()'"’]/g, "");

  // 화면용 AI 이름
  const MODEL = {
    "serpapi/naver-ai-overview": { name: "네이버 AI 브리핑", group: "naver" },
    "serpapi/naver-ai-mode": { name: "네이버 AI 탭", group: "naver" },
    "openai/gpt-6-luna": { name: "ChatGPT", sub: "GPT-6 Luna", group: "chat" },
    "anthropic/claude-haiku-5.5": { name: "Claude", sub: "Haiku 5.5", group: "chat" },
    "google/gemini-3.5-flash-lite": { name: "Gemini", sub: "3.5 Flash-Lite", group: "google" },
    "serpapi/google-ai-overview": { name: "구글 AI 개요", group: "google" },
  };
  const mName = (m) => (MODEL[m.id] && MODEL[m.id].name) || m.name || m.id;
  const mSub = (m) => (MODEL[m.id] && MODEL[m.id].sub) || (MODEL[m.id] ? "" : m.name !== mName(m) ? m.name : "");
  const mGroup = (m) => (MODEL[m.id] && MODEL[m.id].group) || (/naver/.test(m.id) ? "naver" : /google|gemini/.test(m.id) ? "google" : "chat");

  // 인용 출처를 사장님 말로
  const SRC = [
    [/(^|\.)place\.naver\.com$|^map\.naver\.com$/, "네이버 지도·플레이스", "place"],
    [/(^|\.)blog\.naver\.com$/, "네이버 블로그", "blog"],
    [/^cafe\.naver\.com$/, "네이버 카페", "community"],
    [/naver\.com$/, "네이버(기타)", "naver"],
    [/daangn\.com$/, "당근", "daangn"],
    [/instagram\.com$/, "인스타그램", "insta"],
    [/youtube\.com$|youtu\.be$/, "유튜브", "youtube"],
    [/^pf\.kakao\.com$|kakao\.com$|^place\.map\.kakao|daum\.net$/, "카카오맵·카카오 채널", "kakao"],
    [/diningcode\.com$|siksinhot\.com$|mangoplate\.com$|catchtable|tabling/, "맛집 정보 사이트", "dining"],
    [/google\.com$|goo\.gl$/, "구글(지도 등)", "google"],
    [/\.go\.kr$|\.or\.kr$/, "공공기관·지자체", "public"],
    [/tistory\.com$|brunch\.co\.kr$|velog\.io$/, "개인 블로그", "blog2"],
  ];
  const srcOf = (domain, type) => {
    for (const [re, label, kind] of SRC) if (re.test(domain || "")) return { label, kind };
    if (type === "directory") return { label: "업종 정보·예약 사이트", kind: "directory" };
    if (type === "media") return { label: "언론 기사", kind: "media" };
    if (type === "community") return { label: "온라인 커뮤니티", kind: "community" };
    return { label: "기타 웹사이트", kind: "site" };
  };

  let INDEX = null;
  const cache = new Map();
  const getJSON = (url) => {
    const v = INDEX && INDEX.updated ? (url.includes("?") ? "&" : "?") + "v=" + encodeURIComponent(INDEX.updated) : "";
    if (!cache.has(url)) {
      // 12초가 지나도 응답이 없으면 요청을 멈추고(AbortError) 화면에 '다시 불러오기'를 보여 줌
      const ctl = typeof AbortController === "function" ? new AbortController() : null;
      const stop = setTimeout(() => ctl && ctl.abort(), 12000);
      const p = fetch(url + v, ctl ? { signal: ctl.signal } : {})
        .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
        .finally(() => clearTimeout(stop));
      p.catch(() => cache.delete(url)); // 실패한 요청은 다시 시도할 수 있게
      cache.set(url, p);
    }
    return cache.get(url);
  };
  // 4초가 지나도 끝나지 않으면 로딩 문구를 '응답이 늦어지고 있습니다'로 바꿈
  const slowNote = (el, ms = 4000) => {
    const t = setTimeout(() => { const l = el && el.querySelector(".loading"); if (l) l.textContent = "응답이 늦어지고 있습니다. 잠시만 기다려 주십시오… (12초가 지나면 중단하고 다시 불러오기 버튼을 보여 드립니다)"; }, ms);
    return () => clearTimeout(t);
  };
  const errText = (e) => (e && e.name === "AbortError" ? "응답이 12초 넘게 없어 멈춤" : navigator.onLine ? "응답 오류" : "인터넷 연결 끊김");

  const form = $("#form"), regionSel = $("#region"), leafSel = $("#leaf"), shopIn = $("#shop"), hint = $("#hint"), report = $("#report");
  let names = {}; // leaf -> [가게 이름]

  const DEFAULT_HINT = "가게 이름을 비워 두면 그 동네 업종 전체를 봅니다.";

  async function init() {
    try {
      INDEX = await getJSON("data/index.json");
    } catch (e) {
      $("#coverage").innerHTML = "<li>데이터를 불러오지 못했습니다. 잠시 뒤 새로고침해 주세요.</li>";
      return;
    }
    const regs = Object.entries(INDEX.regions || {}).filter(([, r]) => r.leaves && r.leaves.length);
    if (!regs.length) { $("#coverage").innerHTML = "<li>아직 측정 자료가 들어오지 않았습니다. 잠시 뒤 다시 열어 주세요.</li>"; return; }
    const leafCount = new Set(regs.flatMap(([, r]) => r.leaves)).size;
    const weeks = regs.map(([, r]) => r.week).filter(Boolean).sort();
    $("#coverage").innerHTML =
      `<li>검진 가능 지역 <b>${regs.length}</b>곳</li><li>업종 <b>${leafCount}</b>종</li><li>검사 AI <b>${(INDEX.models || []).length || 6}</b>종</li>` +
      (weeks.length ? `<li>최신 측정 <b>${esc(fmtDate(weeks[weeks.length - 1]))}</b> 주</li>` : "");

    const groups = {};
    for (const [slug, r] of regs) {
      const g = r.level === "sido" ? r.name : r.parent || "기타";
      (groups[g] ||= []).push([slug, r]);
    }
    const order = Object.keys(groups).sort((a, b) => a.localeCompare(b, "ko"));
    regionSel.innerHTML = '<option value="">지역을 고르세요</option>' + order.map((g) => {
      const list = groups[g].sort((a, b) => (a[1].level === "sido" ? -1 : b[1].level === "sido" ? 1 : a[1].name.localeCompare(b[1].name, "ko")));
      return `<optgroup label="${esc(g)}">` + list.map(([slug, r]) =>
        `<option value="${esc(slug)}">${esc(r.level === "sido" ? r.name + " 전체" : shortSido(r.parent) + r.name)}</option>`).join("") + "</optgroup>";
    }).join("");

    const p = new URLSearchParams(location.search);
    if (p.get("r") && INDEX.regions[p.get("r")]) {
      regionSel.value = p.get("r");
      if (p.get("n")) shopIn.value = p.get("n");
      await onRegion();
      if (p.get("c") && INDEX.regions[p.get("r")].leaves.includes(p.get("c"))) leafSel.value = p.get("c");
      if (leafSel.value) run(false, p.get("x") === "1");
    } else if (p.get("r")) {
      report.hidden = false;
      report.innerHTML = '<div class="empty">주소에 적힌 지역의 측정 자료가 지금은 없습니다. 위 문진표에서 지역을 다시 골라 주십시오.</div>';
    }
  }

  const SIDO_SHORT = {
    "경기도": "경기", "강원도": "강원", "강원특별자치도": "강원", "충청북도": "충북", "충청남도": "충남",
    "전라북도": "전북", "전북특별자치도": "전북", "전라남도": "전남", "경상북도": "경북", "경상남도": "경남",
    "제주특별자치도": "제주",
  };
  const shortSido = (p) => (p ? (SIDO_SHORT[p] || p.replace(/(특별자치시|특별자치도|특별시|광역시)$/, "")) + " " : "");
  // GenRank.com 원자료 페이지 주소
  const GR = "https://www.genrank.com/ko-kr";
  const slugify = (n) => String(n || "").toLowerCase().normalize("NFC").replace(/[^0-9a-z\uac00-\ud7a3\u3131-\u318e]+/g, "-").replace(/-+/g, "-").replace(/^-|-$/g, "");
  const grQ = (it) => `${GR}/q/${encodeURIComponent(it.slug)}`;
  const grCat = (leaf, slug) => `${GR}/c/${encodeURIComponent(leaf)}/r/${encodeURIComponent(slug)}`;
  const grE = (it, id, name, slug) => `${GR}/e/${encodeURIComponent((it.slugs && it.slugs[id]) || `${slugify(name)}-${slug}`)}`;
  const ext = (url, label, cls = "gr-link") => `<a class="${cls}" href="${esc(url)}" target="_blank" rel="noopener">${esc(label)} ↗</a>`;
  const addDays = (d, n) => { const t = new Date(d + "T00:00:00+09:00"); t.setDate(t.getDate() + n); return t; };
  const ymd = (t) => `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}-${String(t.getDate()).padStart(2, "0")}`;

  const fmtDate = (d) => { const [y, m, dd] = String(d).split("-"); return y ? `${y}. ${+m}. ${+dd}.` : d; };

  async function onRegion() {
    const slug = regionSel.value;
    names = {};
    $("#shoplist").innerHTML = "";
    if (!slug) { leafSel.innerHTML = '<option value="">먼저 지역을 고르세요</option>'; onShop(); return; }
    const r = INDEX.regions[slug];
    const keep = leafSel.value;
    leafSel.innerHTML = '<option value="">업종을 고르세요</option>' +
      r.leaves.map((k) => `<option value="${esc(k)}">${esc(INDEX.leaves[k] || k)}</option>`).join("");
    if (r.leaves.includes(keep)) leafSel.value = keep;
    try { names = await getJSON(`data/r/${slug}/names.json`); }
    catch (e) { names = {}; hint.className = "hint"; hint.textContent = "가게 이름 목록을 불러오지 못했습니다. 이름을 직접 적어도 검진할 수 있습니다."; }
    const seen = new Set(), opts = [];
    for (const [leaf, list] of Object.entries(names)) for (const n of list) {
      if (!seen.has(n)) { seen.add(n); opts.push(`<option value="${esc(n)}">${esc(INDEX.leaves[leaf] || "")}</option>`); }
    }
    $("#shoplist").innerHTML = opts.join("");
    onShop();
  }

  const leavesOf = (name) => {
    const k = norm(name);
    return k ? Object.entries(names).filter(([, l]) => l.some((n) => norm(n) === k)).map(([leaf]) => leaf) : [];
  };

  function onShop() {
    const n = shopIn.value.trim();
    if (!n) { hint.className = "hint"; hint.textContent = DEFAULT_HINT; return; }
    if (!regionSel.value) { hint.className = "hint"; hint.textContent = "먼저 지역을 고르세요."; return; }
    const hit = leavesOf(n);
    if (hit.length) {
      hint.className = "hint found";
      hint.textContent = `최근 4주 AI 답변 기록에 있는 이름입니다 (${hit.map((l) => INDEX.leaves[l] || l).join(", ")}).`;
      if (!leafSel.value || !hit.includes(leafSel.value)) leafSel.value = hit[0];
    } else {
      hint.className = "hint";
      hint.textContent = "기록에서 똑같은 이름을 찾지 못했습니다. 업종을 고르고 검진하면 비슷한 이름부터 확인해 드립니다.";
    }
  }

  regionSel.addEventListener("change", onRegion);
  shopIn.addEventListener("input", onShop);
  form.addEventListener("submit", (e) => { e.preventDefault(); run(true, false); });

  // ---------- 검진 ----------
  async function run(push, confirmed) {
    const slug = regionSel.value, leaf = leafSel.value, shop = shopIn.value.trim();
    if (!slug || !leaf) return;
    report.hidden = false;
    report.innerHTML = '<div class="loading" role="status">검진 중입니다…</div>';
    let it;
    const done = slowNote(report);
    try { it = await getJSON(`data/r/${slug}/${leaf}.json`); done(); }
    catch (e) {
      done();
      report.innerHTML = `<div class="empty err">이 지역·업종의 측정 자료를 불러오지 못했습니다(${esc(errText(e))}). <button class="btn" data-retry>다시 불러오기</button></div>`;
      $("[data-retry]", report).addEventListener("click", () => run(push, confirmed));
      return;
    }
    const q = new URLSearchParams({ r: slug, c: leaf });
    if (shop) q.set("n", shop);
    if (confirmed) q.set("x", "1");
    if (push) history.pushState(null, "", location.pathname + "?" + q.toString());
    const view = render(it, slug, leaf, shop, confirmed);
    report.innerHTML = view.html;
    bindActions(view);
    const h = $(".doc-title h2", report);
    if (h) { h.setAttribute("tabindex", "-1"); h.focus({ preventScroll: true }); }
    report.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function analyse(it) {
    const models = it.models.filter((m) => it.resp[m.id]);
    const okModels = models.filter((m) => it.resp[m.id].ok);
    const okIds = new Set(okModels.map((m) => m.id));
    const ents = {};
    const touch = (id) => (ents[id] ||= { id, name: it.names[id] || "", rank: {}, m4: 0, hits: 0 });
    for (const m of okModels) for (const [id, rank] of it.resp[m.id].top) { const e = touch(id); e.rank[m.id] = rank; e.hits++; }
    for (const [id, per] of Object.entries(it.cells || {})) {
      const e = touch(id);
      for (const [mid, c] of Object.entries(per)) if (okIds.has(mid)) e.m4 += c[1];
    }
    const t4 = okModels.reduce((s, m) => s + (it.trials[m.id] || 0), 0);
    const list = Object.values(ents).filter((e) => e.name);
    for (const e of list) { const rs = Object.values(e.rank); e.best = rs.length ? Math.min(...rs) : 99; }
    // 정렬: 이번 주 꼽은 AI 수 → 4주 추천 횟수 (GenRank 공식 순위 아님)
    list.sort((a, b) => b.hits - a.hits || b.m4 - a.m4 || a.best - b.best);
    return { models, okModels, list, t4, maxHits: list.length ? list[0].hits : 0 };
  }

  // 편집 거리 기반 유사도
  function sim(a, b) {
    if (!a || !b) return 0;
    const m = a.length, n = b.length, d = Array.from({ length: m + 1 }, (_, i) => [i]);
    for (let j = 1; j <= n; j++) d[0][j] = j;
    for (let i = 1; i <= m; i++) for (let j = 1; j <= n; j++)
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    return 1 - d[m][n] / Math.max(m, n);
  }

  function findSubject(it, A, shop, confirmed) {
    if (!shop) return null;
    const k = norm(shop);
    const pool = Object.entries(it.names).map(([id, name]) => A.list.find((e) => e.id === id) || { id, name, rank: {}, m4: 0, hits: 0 });
    const exact = pool.find((e) => norm(e.name) === k);
    if (exact) return { ...exact, match: "exact" };
    if (confirmed) return { name: shop, unknown: true, hits: 0, m4: 0, rank: {} };
    const cand = pool.map((e) => {
      const nk = norm(e.name);
      let s = sim(k, nk);
      if (k.length >= 2 && nk.includes(k)) s = Math.max(s, 0.75);           // '라파테' → '라파테 본점'
      if (nk.length >= 3 && k.includes(nk)) s = Math.max(s, 0.7);           // '스타벅스 범어점' → '스타벅스 범어'
      return { e, s };
    }).filter((x) => x.s >= 0.6).sort((a, b) => b.s - a.s).slice(0, 6).map((x) => x.e);
    if (cand.length) return { name: shop, candidates: cand, hits: 0, m4: 0, rank: {} };
    return { name: shop, unknown: true, hits: 0, m4: 0, rank: {} };
  }

  function grade(e, n) {
    if (e.hits && e.hits >= Math.ceil(n / 2)) return { c: "A", t: "정상", s: "잘 보임" };
    if (e.hits >= 2) return { c: "B", t: "정상(경계)", s: "일부 보임" };
    if (e.hits === 1) return { c: "C", t: "요주의", s: "한 곳만 보임" };
    if (e.m4 > 0) return { c: "D", t: "재검 필요", s: "가끔 보임" };
    return { c: "E", t: "미검출", s: "AI 답변에 없음" };
  }

  function verdictText(e, A, it) {
    const n = A.okModels.length;
    const yes = A.okModels.filter((m) => e.rank[m.id]).map((m) => `${mName(m)}(${e.rank[m.id]}번째)`);
    const top = A.list[0];
    const good = yes.length ? `좋은 소식 — 이번 주 이 가게를 추천한 AI: ${yes.join(", ")}` : "";
    let gap;
    if (yes.length === n) gap = "이번 주 측정한 AI 모두가 추천했습니다.";
    else if (yes.length) gap = `나머지 ${n - yes.length}곳의 답변에는 나오지 않았습니다.`;
    else if (e.m4) gap = `이번 주에는 나오지 않았지만 최근 4주 동안 ${e.m4}번 추천된 적이 있습니다.`;
    else if (e.unknown) gap = `최근 4주 동안 ${n}개 AI의 답변에 이 이름이 나온 기록이 없습니다. 지점명·띄어쓰기가 다른 이름으로 알려져 있을 수도 있습니다.`;
    else gap = `최근 4주 동안 ${n}개 AI의 추천 답변에 나오지 않았습니다.`;
    const cmp = top && top.hits ? `비교: 이번 주 가장 많은 AI가 꼽은 가게는 ${top.name}(AI ${top.hits}곳, 최근 4주 ${top.m4}번)` +
      (e.id === top.id ? " — 바로 이 가게입니다." : `, 이 가게는 AI ${e.hits}곳, 최근 4주 ${e.m4}번.`) : "";
    return { good, gap, cmp };
  }

  function citeStats(it, A) {
    const by = {};
    for (const m of A.okModels) {
      const seen = new Set();
      for (const [domain, type] of it.resp[m.id].cite || []) {
        const s = srcOf(domain, type);
        if (seen.has(s.label)) continue;
        seen.add(s.label);
        (by[s.label] ||= { ...s, n: 0, models: [] }).n++;
        by[s.label].models.push(m);
      }
    }
    return Object.values(by).sort((a, b) => (a.kind === "site") - (b.kind === "site") || b.n - a.n);
  }

  // 처방: 이번 주 같은 질문에서 AI들이 인용한 자료와 놓친 AI를 근거로 고름
  function prescribe(A, subj, cites) {
    const n = A.okModels.length;
    const has = (k) => cites.find((c) => c.kind === k);
    const missed = A.okModels.filter((m) => !(subj && subj.rank && subj.rank[m.id]));
    const missedBy = (g) => missed.filter((m) => mGroup(m) === g);
    const rx = [];
    const add = (kind, w, t, d, e) => rx.push({ kind, w, t, d, e });
    const p = has("place");
    if (p) add("place", p.n + missedBy("naver").length * 1.5, "네이버 플레이스 정보를 빈칸 없이 채우십시오",
      "영업시간·메뉴·가격·사진·주차 정보를 최신으로 넣고, 방문자 리뷰에 답글을 다는 것이 기본입니다.",
      `근거: 이번 주 AI ${n}곳 중 ${p.n}곳이 네이버 지도·플레이스를 인용` + (missedBy("naver").length ? `, ${missedBy("naver").map(mName).join("·")}에는 이 가게가 없음` : ""));
    const b = has("blog");
    if (b) add("blog", b.n, "진짜 손님 후기가 블로그에 쌓이게 하십시오",
      "가게 이름(지점명 포함)과 동네 이름이 함께 적힌 후기가 AI 답변의 재료가 됩니다. 대가를 준 후기는 '협찬·광고' 표시 의무를 지켜야 합니다.",
      `근거: AI ${b.n}곳이 네이버 블로그를 인용`);
    const k = has("kakao");
    if (k) add("kakao", k.n, "카카오맵 장소 정보와 카카오톡 채널을 정리하십시오",
      "카카오맵 장소 정보의 영업시간·전화번호를 맞추고, 카카오톡 채널 소개글에 업종과 대표 메뉴·서비스를 적으십시오.",
      `근거: AI ${k.n}곳이 카카오맵·카카오 채널을 인용`);
    const d = has("daangn");
    if (d) add("daangn", d.n, "당근 비즈프로필을 등록·정리하십시오",
      "동네 기반 질문에서 당근 가게 정보가 인용됩니다. 소개 글에 업종과 대표 메뉴·서비스를 분명히 적으십시오.",
      `근거: AI ${d.n}곳이 당근을 인용`);
    const g = has("google");
    const mg = missedBy("google");
    if (g || mg.length) add("google", (g ? g.n : 0) + mg.length, "구글 비즈니스 프로필(구글 지도)을 등록하십시오",
      "구글 AI 개요·Gemini는 구글 지도 정보를 참고합니다. 무료로 등록해 주소·영업시간·사진을 넣으십시오.",
      (g ? `근거: AI ${g.n}곳이 구글을 인용` : "근거: 구글 계열 AI") + (mg.length ? `, ${mg.map(mName).join("·")}에는 이 가게가 없음` : ""));
    const din = has("dining") || has("directory");
    if (din) add(din.kind, din.n, "업종 정보·맛집 사이트에 올라 있는지 확인하십시오",
      "다이닝코드 같은 목록형·예약 사이트에 가게가 있는지, 주소·상호가 맞는지 확인하십시오.",
      `근거: AI ${din.n}곳이 ${din.label}를 인용`);
    const ig = has("insta");
    if (ig) add("insta", ig.n, "인스타그램 소개란에 상호·동네·업종을 글자로 적으십시오",
      "사진만으로는 AI가 가게를 알아보기 어렵습니다. 소개란과 게시물에 동네 이름과 업종을 글자로 남기십시오.",
      `근거: AI ${ig.n}곳이 인스타그램을 인용`);
    const pub = has("public");
    if (pub) add("public", pub.n, "지자체·공공기관 인증 목록을 확인하십시오",
      "지역 인증 업소, 관광 안내 목록 같은 공공 자료가 인용됩니다. 신청할 수 있는 인증이 있는지 구청·시청에 문의해 보십시오.",
      `근거: AI ${pub.n}곳이 공공기관 자료를 인용`);
    add("intro", missed.length ? 1.2 : 0.4, "소개글을 '동네 + 업종 + 강점' 한 문장으로 통일하십시오",
      "플레이스·인스타·당근 소개란에 \"수성못 앞 베이커리 카페, 매일 굽는 빵\"처럼 같은 문장을 쓰면 여러 AI가 같은 가게로 알아보기 쉽습니다.",
      missed.length ? `근거: 이번 주 ${missed.map(mName).join("·")}에 이 가게가 없음` : "근거: 꾸준한 노출 유지");
    add("name", 0.5, "상호 표기를 어디서나 똑같이 쓰십시오",
      "'○○커피 수성못점'과 '○○ 커피'처럼 표기가 다르면 AI가 서로 다른 가게로 볼 수 있습니다. 지도·SNS·간판의 이름을 맞추십시오.",
      "근거: GenRank.com도 지점명 단위로 가게를 구분해 측정");
    return rx.sort((a, b) => b.w - a.w).slice(0, 5);
  }

  // 처방을 화면에서 바로 이어 하는 도구: 바로가기·문구 만들기·복사
  function rxActions(kind, ctx) {
    const q = encodeURIComponent(ctx.query);
    const L = (url, label) => `<a class="btn" href="${esc(url)}" target="_blank" rel="noopener">${esc(label)} ↗</a>`;
    const C = (text, label) => `<button class="btn" data-copy="${esc(text)}">${esc(label)}</button>`;
    const intro = `<button class="btn" data-tool="intro">소개 문구 만들기</button>`;
    const map = {
      place: [L(`https://map.naver.com/p/search/${q}`, "네이버 지도에서 우리 가게 찾기"), L("https://new.smartplace.naver.com/", "스마트플레이스에서 정보 고치기")],
      blog: [C(`${ctx.shop || "저희 가게"}를 찾아 주셔서 감사합니다. 방문 후기를 블로그에 남겨 주시면 큰 힘이 됩니다. 글에 '${ctx.shop || "가게 이름"}'과 '${ctx.town}'을 함께 적어 주세요.`, "후기 부탁 문구 복사")],
      kakao: [L(`https://map.kakao.com/?q=${q}`, "카카오맵에서 찾기"), L("https://business.kakao.com/", "카카오 비즈니스")],
      daangn: [L("https://business.daangn.com/", "당근 비즈프로필")],
      google: [L(`https://www.google.com/maps/search/?api=1&query=${q}`, "구글 지도에서 찾기"), L("https://www.google.com/business/", "구글 비즈니스 프로필 등록")],
      insta: [intro],
      intro: [intro],
      name: ctx.shop ? [C(ctx.shop, "상호 표기 복사")] : [],
    };
    const a = map[kind] || [];
    return a.length ? `<div class="rx-act">${a.join("")}</div>` : "";
  }

  function render(it, slug, leaf, shop, confirmed) {
    const A = analyse(it);
    const n = A.okModels.length;
    const leafName = INDEX.leaves[leaf] || leaf;
    const regionName = (it.parent ? it.parent + " " : "") + (it.region || "");
    const meta = INDEX.regions[slug] || {};
    const no = `AIC-${(it.week || "").replace(/-/g, "")}-${slug.replace(/[^a-z]/gi, "").slice(0, 6).toUpperCase()}`;
    const ageDays = it.week ? Math.floor((Date.now() - new Date(it.week + "T00:00:00+09:00").getTime()) / 864e5) : 0;
    const dots = (k) => `<span class="dots" role="img" aria-label="AI ${n}곳 중 ${k}곳">` +
      Array.from({ length: n }, (_, i) => (i < k ? "●" : '<span class="off">●</span>')).join("") + "</span>";

    let h = `<div class="actions"><button class="btn" data-a="card">결과 카드 저장</button><button class="btn" data-a="share">공유하기</button><button class="btn" data-a="print">인쇄·PDF</button><button class="btn" data-a="again">다른 가게 검진</button></div>`;
    h += `<article class="paper"><div class="doc-top"><span>검진번호 ${esc(no)}</span><span>측정 주차 ${esc(fmtDate(it.week))} · 방법론 v${esc(it.mv)}</span></div>`;
    if (ageDays > 8) h += `<p class="stale">이 자료는 ${ageDays}일 전 주차 측정분입니다. 최신 측정이 반영되기 전일 수 있습니다.</p>`;
    h += `<div class="doc-title"><h2>AI 노출 건강검진 결과통보서</h2><p>손님이 AI에게 실제로 묻는 질문으로 검사했습니다</p></div>`;

    if (!n) {
      h += `<div class="empty">이번 주 이 지역·업종은 측정된 AI 답변이 없습니다. 다른 업종이나 지역을 골라 주십시오.</div></article>`;
      return { html: h };
    }
    const subj = findSubject(it, A, shop, confirmed);

    // ① 수검자
    h += `<div class="sec"><h3><span class="no">①</span>수검자 정보</h3><table class="info">
      <tr><th>가게</th><td class="subject" colspan="3">${esc(subj ? subj.name : `${regionName} ${leafName} 전체`)}${subj && subj.id ? ext(grE(it, subj.id, subj.name, slug), "GenRank.com 가게 페이지") : ""}</td></tr>
      <tr><th>지역</th><td>${esc(regionName)}</td><th>업종</th><td>${esc(leafName)}${ext(grCat(leaf, slug), "지역 순위")}</td></tr>
      <tr><th>검진 질문</th><td colspan="3">“${esc(it.q)}”${ext(grQ(it), "GenRank.com 원자료")}</td></tr>
      <tr><th>검사 AI</th><td colspan="3">${A.okModels.map((m) => esc(mName(m))).join(" · ")} <small class="mute">(${n}곳)</small></td></tr></table></div>`;

    // ② 이름 확인 또는 판정
    let g = null;
    if (subj && subj.candidates) {
      h += `<div class="sec"><h3><span class="no">②</span>이름 확인</h3><div class="confirm">
        <p>‘${esc(shop)}’와 똑같은 이름은 기록에 없습니다. 혹시 이 가운데 있습니까?</p>
        <div class="picks">${subj.candidates.map((c) => `<button class="btn" data-pick="${esc(c.name)}">${esc(c.name)}</button>`).join("")}</div>
        <button class="btn btn-ghost" data-none="1">목록에 없습니다 — ‘${esc(shop)}’로 검진</button></div></div>`;
    } else if (subj) {
      g = grade(subj, n);
      const v = verdictText(subj, A, it);
      h += `<div class="sec"><h3><span class="no">②</span>종합판정<small>추천한 AI 수 기준 · 이 서비스의 자체 판정</small></h3>
        <div class="verdict"><div class="stamp g-${g.c}"><div><b>${esc(g.t)}</b><i>${esc(g.s)}</i></div></div>
        <div><h4>이번 주 AI ${n}곳 중 <span class="g-${g.c}">${subj.hits}곳</span>이 추천</h4>
        ${v.good ? `<p class="good">${esc(v.good)}</p>` : ""}<p>${esc(v.gap)}</p>
        <div class="meter" aria-hidden="true">${Array.from({ length: n }, (_, i) => `<span class="${i < subj.hits ? "on" : ""}"></span>`).join("")}</div>
        ${v.cmp ? `<div class="meter-cap">${esc(v.cmp)}</div>` : ""}</div></div></div>`;
    } else {
      const shown = A.list.filter((e) => e.hits).length;
      h += `<div class="sec"><h3><span class="no">②</span>동네 총평</h3><div class="verdict"><div class="stamp g-B"><div><b>${shown}곳</b><i>이번 주 추천</i></div></div>
        <div><h4>${esc(regionName)} ${esc(leafName)} — 이번 주 AI가 꼽은 가게 ${shown}곳</h4><p>최근 4주 동안 한 번이라도 AI 답변에 오른 가게는 ${A.list.filter((e) => e.m4 || e.hits).length}곳입니다. 가게 이름을 넣으면 가게별 판정을 받을 수 있습니다.</p></div></div></div>`;
    }

    // ③ AI별 결과
    if (subj && !subj.candidates) {
      const top = A.list[0];
      h += `<div class="sec"><h3><span class="no">③</span>AI별 검사 결과<small>“최근 4주” = 매주 1번씩 물은 결과 중 추천된 횟수 · ${ext(grQ(it), "원자료")}</small></h3><table><thead><tr><th>검사 항목(AI)</th><th class="num">이번 주</th><th class="num">최근 4주</th><th class="num hide-sm">가장 많이 꼽힌 가게</th><th class="num">판정</th></tr></thead><tbody>`;
      for (const m of A.models) {
        const r = it.resp[m.id];
        if (!r.ok) { h += `<tr><td>${esc(mName(m))}</td><td class="num" colspan="4"><span class="flag f-na">이번 주 측정 오류</span></td></tr>`; continue; }
        const c = subj.id ? (it.cells[subj.id] || {})[m.id] : null;
        const tc = top ? (it.cells[top.id] || {})[m.id] : null;
        const tr = it.trials[m.id] || 0;
        const rank = subj.rank[m.id];
        const flag = rank ? (rank <= 3 ? ["f-ok", "추천"] : ["f-mid", "추천(하위)"]) : c && c[1] ? ["f-mid", "가끔"] : ["f-low", "없음"];
        h += `<tr><td><b>${esc(mName(m))}</b> <small class="mute">${esc(mSub(m))}</small></td>
          <td class="num">${rank ? `<b>${rank}번째</b>` : "—"}</td><td class="num">${tr ? `${tr}번 중 ${c ? c[1] : 0}번` : "—"}</td>
          <td class="num hide-sm">${top && top.rank[m.id] ? top.rank[m.id] + "번째" : "—"} · ${tc ? tc[1] : 0}번${top ? `<br><small><a href="${esc(grE(it, top.id, top.name, slug))}" target="_blank" rel="noopener">${esc(top.name)}</a></small>` : ""}</td>
          <td class="num"><span class="flag ${flag[0]}">${flag[1]}</span></td></tr>`;
      }
      h += `</tbody></table><p class="note">‘n번째’는 그 AI 답변 목록에 나온 순서입니다.</p></div>`;

      const says = A.okModels.map((m) => [m, subj.id ? (it.resp[m.id].say || {})[subj.id] : null]).filter((x) => x[1]);
      h += `<div class="sec"><h3><span class="no">④</span>AI가 남긴 소견<small>이번 주 답변 원문 중 가게 이름이 그대로 나온 문장 · ${ext(grQ(it), "답변 원문")}</small></h3>`;
      h += says.length ? `<div class="quotes">${says.map(([m, s]) => `<blockquote class="quote"><cite>${esc(mName(m))}</cite><p>${esc(s)}</p></blockquote>`).join("")}</div>`
        : `<div class="empty">${subj.hits ? "추천은 받았지만 가게를 따로 소개한 문장은 없었습니다(목록에 이름만 나옴)." : "이번 주 어떤 AI도 이 가게를 소개하지 않았습니다."} 아래 ⑤·⑥을 비교해 보십시오.</div>`;
      h += `</div>`;
    }

    // ⑤ 출처
    const cites = citeStats(it, A);
    const rx = prescribe(A, subj && !subj.candidates ? subj : null, cites);
    const rxShop = subj && !subj.candidates ? subj.name : "";
    const rxCtx = { shop: rxShop, town: it.region || regionName, query: rxShop ? `${it.region || ""} ${rxShop}`.trim() : `${regionName} ${leafName}` };
    const rxKinds = new Set(rx.map((r) => r.kind));
    const named = cites.filter((c) => c.kind !== "site");
    const pinned = named.filter((c, i) => i < 6 || rxKinds.has(c.kind));
    const other = cites.find((c) => c.kind === "site");
    const maxN = Math.max(1, ...cites.map((c) => c.n));
    h += `<div class="sec"><h3><span class="no">⑤</span>AI가 참고한 자료<small>같은 질문에 답하며 인용한 출처 · AI ${n}곳 기준 · ${ext(grQ(it), "원자료")}</small></h3>`;
    h += cites.length ? [...pinned, ...(other ? [other] : [])].map((c) => `<div class="src-row"><div class="nm">${esc(c.label)}<small>${c.models.map((m) => esc(mName(m))).join(", ")}</small></div><div class="b"><span class="bar" style="width:${Math.round((c.n / maxN) * 100)}%"></span></div><div class="ct">${c.n} / ${n}곳</div></div>`).join("")
      : `<div class="empty">이번 주 답변에 인용 자료가 없었습니다.</div>`;
    h += `</div>`;

    // ⑥ 이웃 가게
    const shown = A.list.filter((e) => e.hits || e.m4).slice(0, 10);
    const me = subj && subj.id ? A.list.find((e) => e.id === subj.id) : null;
    if (me && !shown.includes(me)) shown.push(me);
    h += `<div class="sec"><h3><span class="no">⑥</span>이번 주 AI가 꼽은 가게<small>꼽은 AI가 많은 차례 · GenRank.com 공식 순위 아님 · ${ext(grCat(leaf, slug), "GenRank.com 지역 순위")}</small></h3><table><thead><tr><th>가게 <small class="mute">(누르면 검진)</small></th><th class="num">꼽은 AI</th><th class="num hide-sm">최근 4주</th></tr></thead><tbody>`;
    for (const e of shown) h += `<tr class="${me && e === me ? "me" : ""}"><td><button class="link" data-pick="${esc(e.name)}">${esc(e.name)}</button>${ext(grE(it, e.id, e.name, slug), "GenRank")}</td><td class="num">${dots(e.hits)} ${e.hits}곳</td><td class="num hide-sm">${e.m4}번</td></tr>`;
    if (!shown.length) h += `<tr><td colspan="3">이번 주 AI가 꼽은 가게가 없습니다.</td></tr>`;
    h += `</tbody></table></div>`;

    // ⑦ 처방
    h += `<div class="sec"><h3><span class="no">⑦</span>처방전<small>이번 주 인용 자료를 근거로 고른 일반 안내 · 노출을 보장하지 않음</small></h3><div class="rx"><ol>${rx.map((r, i) => `<li class="${i === 0 ? "first" : ""}">${i === 0 ? '<span class="today">오늘 할 일</span>' : ""}<b>${esc(r.t)}</b><span>${esc(r.d)}</span><br><em>${esc(r.e)}</em>${rxActions(r.kind, rxCtx)}</li>`).join("")}</ol>
      <div class="tool" id="introTool" hidden><label for="t-town">동네</label><input id="t-town" value="${esc(rxCtx.town)}">
        <label for="t-kind">업종</label><input id="t-kind" value="${esc(leafName)}">
        <label for="t-plus">우리 가게만의 강점 한 가지</label><input id="t-plus" placeholder="예: 매일 아침 굽는 빵, 주차 3대">
        <output id="t-out" aria-live="polite"></output><button class="btn" data-copy-out="t-out">문구 복사</button>
        <p class="note">이 문장을 네이버 플레이스·인스타그램·당근 소개란에 똑같이 넣으십시오.</p></div></div></div>`;
    // ⑧ 재검: 다음 주 측정 뒤 다시 보게
    const nextMon = addDays(it.week, 8);
    h += `<div class="sec recheck-sec"><h3><span class="no">⑧</span>재검 안내<small>GenRank.com은 매주 새로 측정합니다</small></h3><div class="recheck">
      <p>다음 측정은 <b>${esc(fmtDate(ymd(addDays(it.week, 7))))} 주</b>입니다. <b>${esc(fmtDate(ymd(nextMon)))}(월)</b> 이후 이 결과 주소를 다시 열면 새 측정으로 재검합니다. 처방을 하나 고친 뒤 변화가 있는지 확인해 보십시오.</p>
      <div class="rx-act"><button class="btn" data-a="ics">재검 일정 캘린더에 넣기</button><button class="btn" data-a="copyurl">결과 주소 복사</button>
      <a class="btn" href="r/${esc(slug)}/${esc(leaf)}/">${esc(regionName)} ${esc(leafName)} 주간 정리 페이지</a></div></div></div>`;

    h += `<div class="doc-foot"><div><b>출처: GenRank.com (Source: GenRank.com)</b> — ${esc(fmtDate(it.week))} 주 측정, 방법론 v${esc(it.mv)}, 질문 “<a href="${esc(grQ(it))}" target="_blank" rel="noopener">${esc(it.q)}</a>”${meta.fetched ? `, 자료 수집 ${esc(fmtDate(meta.fetched.slice(0, 10)))}` : ""}<br>
      판정·비교·처방은 GenRank.com 측정값(추천한 AI 수, 최근 4주 추천 횟수)을 그대로 세어 이 서비스가 정한 안내이며, GenRank.com의 공식 지수·순위나 보증이 아닙니다.<br>
      GenRank.com은 한국 지수를 매주 새로 측정합니다. 다음 주에 재검해 변화를 확인하십시오.</div>
      <div class="sign">AI 노출 건강검진<small>측정 데이터 GenRank.com</small></div></div></article>`;
    return { html: h, it, A, subj, g, regionName, leafName, n, shop };
  }

  // ---------- 결과 카드(이미지) ----------
  function drawCard(view) {
    const { subj, g, regionName, leafName, n, it } = view;
    const W = 1080, H = 1350, c = document.createElement("canvas");
    c.width = W; c.height = H;
    const x = c.getContext("2d");
    const sans = '"Pretendard Variable", Pretendard, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif';
    const serif = '"Noto Serif KR", serif';
    x.fillStyle = "#e9eee9"; x.fillRect(0, 0, W, H);
    x.fillStyle = "#fffffd"; x.fillRect(60, 60, W - 120, H - 120);
    x.strokeStyle = "#cfd6d3"; x.lineWidth = 2; x.strokeRect(80, 80, W - 160, H - 160);
    x.fillStyle = "#16222e"; x.textAlign = "center";
    x.font = `900 60px ${serif}`; x.fillText("AI 노출 건강검진 결과통보서", W / 2, 210);
    x.fillStyle = "#46535f"; x.font = `500 34px ${sans}`;
    x.fillText(`${regionName} · ${leafName}`, W / 2, 280);
    x.fillStyle = "#16222e"; x.font = `800 64px ${sans}`;
    const nm = subj ? subj.name : `${leafName} 전체`;
    x.fillText(nm.length > 16 ? nm.slice(0, 15) + "…" : nm, W / 2, 380);
    const colors = { A: "#1f7a4d", B: "#2f8f5b", C: "#b26a00", D: "#b4470a", E: "#c8102e" };
    const col = g ? colors[g.c] : "#2f8f5b";
    x.save(); x.translate(W / 2, 640); x.rotate(-0.16);
    x.strokeStyle = col; x.lineWidth = 14; x.beginPath(); x.arc(0, 0, 200, 0, Math.PI * 2); x.stroke();
    x.lineWidth = 4; x.beginPath(); x.arc(0, 0, 176, 0, Math.PI * 2); x.stroke();
    x.fillStyle = col; x.font = `900 92px ${serif}`; x.fillText(g ? g.t.replace("(경계)", "") : "총평", 0, 20);
    x.font = `700 32px ${sans}`; x.fillText(g ? g.s : "동네 업종", 0, 80); x.restore();
    x.fillStyle = "#16222e"; x.font = `800 52px ${sans}`;
    x.fillText(subj ? `이번 주 AI ${n}곳 중 ${subj.hits}곳이 추천` : `이번 주 AI가 꼽은 가게 ${view.A.list.filter((e) => e.hits).length}곳`, W / 2, 940);
    const gap = 26, bw = (W - 320 - gap * (n - 1)) / n;
    for (let i = 0; i < n; i++) { x.fillStyle = subj && i < subj.hits ? "#1f7a4d" : "#e4e9e7"; x.fillRect(160 + i * (bw + gap), 990, bw, 26); }
    x.fillStyle = "#46535f"; x.font = `500 30px ${sans}`;
    x.fillText(`질문 “${it.q}” · ${fmtDate(it.week)} 주 측정`, W / 2, 1110);
    x.fillStyle = "#16222e"; x.font = `800 34px ${sans}`;
    x.fillText("출처: GenRank.com", W / 2, 1180);
    x.fillStyle = "#7d8892"; x.font = `500 24px ${sans}`;
    x.fillText("판정은 AI 노출 건강검진의 자체 기준이며 GenRank.com 공식 순위가 아닙니다", W / 2, 1225);
    return c;
  }

  function bindActions(view) {
    report.querySelectorAll("[data-a]").forEach((b) => b.addEventListener("click", async () => {
      const a = b.dataset.a;
      if (a === "print") window.print();
      if (a === "copyurl") copy(location.href, b);
      if (a === "ics" && view.it) {
        const d = ymd(addDays(view.it.week, 8)).replace(/-/g, "");
        const who = view.subj ? view.subj.name : `${view.regionName} ${view.leafName}`;
        const ics = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//AI 노출 건강검진//KO", "BEGIN:VEVENT",
          `UID:${Date.now()}@genrank-ai-checkup`, `DTSTAMP:${new Date().toISOString().replace(/[-:]/g, "").slice(0, 15)}Z`,
          `DTSTART;TZID=Asia/Seoul:${d}T100000`, `DTEND;TZID=Asia/Seoul:${d}T101500`,
          `SUMMARY:AI 노출 건강검진 재검 — ${who}`, `DESCRIPTION:지난주 처방을 고친 뒤 AI 추천에 나오는지 다시 확인하기. 출처: GenRank.com`,
          `URL:${location.href}`, "END:VEVENT", "END:VCALENDAR"].join("\r\n");
        const link = document.createElement("a");
        link.download = "ai-checkup-recheck.ics";
        link.href = URL.createObjectURL(new Blob([ics], { type: "text/calendar" }));
        link.click();
      }
      if (a === "again") { shopIn.value = ""; onShop(); window.scrollTo({ top: 0, behavior: "smooth" }); shopIn.focus(); }
      if (a === "card" && view.it) {
        const c = drawCard(view);
        const link = document.createElement("a");
        link.download = `ai-checkup-${Date.now()}.png`;
        link.href = c.toDataURL("image/png");
        link.click();
      }
      if (a === "share") {
        const text = view.subj && view.g ? `우리 가게 AI 노출 건강검진 결과: ${view.g.t} (AI ${view.n}곳 중 ${view.subj.hits}곳 추천) — 출처: GenRank.com` : "AI 노출 건강검진 — 우리 가게는 AI 눈에 보일까? 출처: GenRank.com";
        try {
          if (navigator.share) await navigator.share({ title: "AI 노출 건강검진", text, url: location.href });
          else { await navigator.clipboard.writeText(`${text}\n${location.href}`); b.textContent = "링크를 복사했습니다"; }
        } catch (e) { /* 사용자가 공유를 취소함 */ }
        setTimeout(() => (b.textContent = "공유하기"), 2000);
      }
    }));
    const copy = async (text, b, done = "복사했습니다") => {
      try { await navigator.clipboard.writeText(text); const t = b.textContent; b.textContent = done; setTimeout(() => (b.textContent = t), 1800); }
      catch (e) { window.prompt("아래 문구를 복사하십시오", text); }
    };
    report.querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", () => copy(b.dataset.copy, b)));
    const tool = $("#introTool", report);
    if (tool) {
      const make = () => {
        const town = $("#t-town", tool).value.trim(), kind = $("#t-kind", tool).value.trim(), plus = $("#t-plus", tool).value.trim();
        $("#t-out", tool).textContent = `${town} ${kind}${plus ? ", " + plus : ""}${view.shop ? " — " + view.shop : ""}`.trim();
      };
      tool.querySelectorAll("input").forEach((i) => i.addEventListener("input", make)); make();
      report.querySelectorAll('[data-tool="intro"]').forEach((b) => b.addEventListener("click", () => { tool.hidden = false; b.closest("li").after(tool); $("#t-plus", tool).focus(); }));
      $("[data-copy-out]", tool).addEventListener("click", (e) => copy($("#t-out", tool).textContent, e.currentTarget));
    }
    report.querySelectorAll("[data-pick]").forEach((b) => b.addEventListener("click", () => { shopIn.value = b.dataset.pick; onShop(); run(true, false); }));
    report.querySelectorAll("[data-none]").forEach((b) => b.addEventListener("click", () => run(true, true)));
  }

  window.addEventListener("popstate", () => location.reload());
  init();
})();
