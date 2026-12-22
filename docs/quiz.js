/* 동네 AI 모의고사 — 출처: GenRank.com (Source: GenRank.com)
 * 문제는 scripts/build_quiz.py가 이번 주 GenRank.com 측정 답변으로 미리 출제해 둔 data/quiz/*.json.
 * 브라우저는 API 키를 다루지 않음. 응시 기록은 이 기기의 브라우저에만 저장.
 */
(() => {
  "use strict";
  // 예전 검진 주소(?r=…&c=…)는 검진 화면으로 보냄
  const P = new URLSearchParams(location.search);
  if (P.get("r") && (P.get("c") || P.get("n"))) { location.replace("check/" + location.search); return; }

  const $ = (s, el = document) => el.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const NUM = ["①", "②", "③", "④", "⑤"];
  const fmt = (d) => { const [y, m, dd] = String(d || "").split("-"); return y ? `${y}. ${+m}. ${+dd}.` : ""; };
  const addDays = (d, n) => { const t = new Date(d + "T00:00:00+09:00"); t.setDate(t.getDate() + n); return t; };
  const ymd = (t) => `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}-${String(t.getDate()).padStart(2, "0")}`;
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* 저장 불가 환경 */ } },
  };
  const GRADE = [[6, 1, "AI 마음을 읽는 사장님"], [5, 2, "동네 AI 박사"], [4, 3, "추천 감각 상위권"], [3, 4, "반타작 — AI는 생각보다 제각각"],
    [2, 6, "AI 추천은 예측 불가"], [1, 7, "다음 회차에 설욕"], [0, 9, "AI도 당신을 모르고, 당신도 AI를 모름"]];
  const gradeOf = (score, n) => { const s = Math.round((score * 6) / (n || 6)); return GRADE.find((g) => s >= g[0]); };

  const stage = $("#stage"), omr = $("#omr"), sel = $("#region");
  let META = null, SET = null, FACTS = null, i = 0, picks = [];

  // 불러오기 상태를 화면에 알림: 4초가 지나면 '늦어짐' 안내, 12초가 지나면 중단하고 '다시 불러오기'
  const net = (t) => { const n = $("#net"); if (n) { n.textContent = t || ""; n.hidden = !t; } };
  const getJSON = (url, ms = 4000, limit = 12000) => new Promise((resolve, reject) => {
    const ctl = typeof AbortController === "function" ? new AbortController() : null;
    const slow = setTimeout(() => {
      const t = "응답이 늦어지고 있습니다. 잠시만 기다려 주십시오… (12초가 지나면 중단하고 다시 불러오기 버튼을 보여 드립니다)";
      const l = $(".loading", stage); if (l) l.textContent = t; else net(t);
    }, ms);
    const stop = setTimeout(() => ctl && ctl.abort(), limit);
    const done = () => { clearTimeout(slow); clearTimeout(stop); net(""); };
    fetch(url, ctl ? { signal: ctl.signal } : {}).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then((j) => { done(); resolve(j); }, (e) => { done(); reject(e); });
  });
  const fail = (msg, retry) => {
    stage.innerHTML = `<div class="empty">${esc(msg)} ${navigator.onLine ? "" : "(인터넷 연결이 끊겼습니다)"} <button class="btn" id="retry">다시 불러오기</button></div>`;
    $("#retry").addEventListener("click", retry);
  };

  async function init() {
    try { META = await getJSON("data/quiz/index.json"); }
    catch (e) { fail(e && e.name === "AbortError" ? "응답이 12초 넘게 없어 불러오기를 멈췄습니다." : "이번 회차 문제지를 불러오지 못했습니다.", init); return; }
    getJSON("data/facts.json").then((f) => (FACTS = f)).catch(() => {});
    $("#kicker").textContent = `제${META.round}회 동네 AI 모의고사 · ${fmt(META.week)} 주 측정으로 출제`;
    const groups = {};
    for (const s of META.sets) (groups[s.level === "sido" ? s.region.replace(/ 전체$/, "") : s.parent || "기타"] ||= []).push(s);
    sel.innerHTML = '<option value="all">전국 (지역 섞어 출제)</option>' + Object.keys(groups).sort((a, b) => a.localeCompare(b, "ko")).map((g) =>
      `<optgroup label="${esc(g)}">` + groups[g].sort((a, b) => (a.level === "sido" ? -1 : b.level === "sido" ? 1 : a.region.localeCompare(b.region, "ko")))
        .map((s) => `<option value="${esc(s.slug)}">${esc(s.region)}</option>`).join("") + "</optgroup>").join("");
    const want = P.get("s") || store.get("mock.region", "all");
    sel.value = [...sel.options].some((o) => o.value === want) ? want : "all";
    sel.addEventListener("change", () => { store.set("mock.region", sel.value); load(sel.value, true); });
    showRecord();
    load(sel.value, false);
  }

  function showRecord() {
    const h = store.get("mock.hist", {});
    const rounds = Object.keys(h).map(Number).sort((a, b) => b - a);
    const el = $("#record");
    if (!rounds.length) { el.textContent = "응시 기록은 이 기기에만 저장됩니다 — 매주 새 회차를 풀면 연속 응시 주수와 점수 변화가 여기에 쌓입니다."; return; }
    let streak = 0;
    for (let k = 0, r = META.round; k < rounds.length && rounds[k] === r; k++, r--) streak++;
    const last = h[rounds[0]];
    const best = Object.values(last).sort((a, b) => b.score - a.score)[0];
    el.hidden = false;
    const prev = rounds[1] && Object.values(h[rounds[1]]).sort((a, b) => b.score - a.score)[0];
    el.textContent = `내 기록: ${rounds.length}회 응시` + (streak > 1 ? ` · ${streak}주 연속` : "") + (best ? ` · 최근 회차 최고 ${best.score}/${best.n}점(${best.region})` : "")
      + (best && prev ? ` · 지난 회차 ${prev.score}/${prev.n}점에서 ${best.score - prev.score >= 0 ? "+" : ""}${best.score - prev.score}점` : "");
  }

  async function load(slug, push) {
    // 첫 화면 HTML에 미리 넣어 둔 1번 문제(전국판)는 새 문제지가 올 때까지 그대로 둠
    const pre = !push && slug === "all" && $(".qbox.pre", stage);
    if (!pre) { stage.innerHTML = '<p class="loading">문제지를 나눠 드리는 중입니다…</p>'; omr.innerHTML = ""; }
    try { SET = await getJSON(`data/quiz/${encodeURIComponent(slug)}.json`); }
    catch (e) { fail(e && e.name === "AbortError" ? "응답이 12초 넘게 없어 불러오기를 멈췄습니다." : "이 지역 문제지를 불러오지 못했습니다.", () => load(slug, push)); return; }
    if (!SET.questions || !SET.questions.length) { stage.innerHTML = '<div class="empty">이번 주 이 지역은 출제할 측정 답변이 부족합니다. 다른 지역을 골라 주십시오.</div>'; return; }
    if (push) history.replaceState(null, "", slug === "all" ? location.pathname : `${location.pathname}?s=${encodeURIComponent(slug)}`);
    i = 0; picks = [];
    $("#sheet-meta").textContent = `${SET.region} · ${SET.questions.length}문항`;
    omr.innerHTML = SET.questions.map((q, k) => `<li data-k="${k}"><span class="omr-n">${k + 1}</span>` +
      q.options.map((_, j) => `<span class="bub" data-j="${j}">${j + 1}</span>`).join("") + "</li>").join("");
    ask();
  }

  function ask() {
    const q = SET.questions[i];
    omr.querySelectorAll("li").forEach((li, k) => li.classList.toggle("now", k === i));
    const quote = q.quote ? `<figure class="jimun"><figcaption>${esc(q.quote[0])}의 이번 주 답변</figcaption><blockquote>${esc(q.quote[1])}</blockquote></figure>` : "";
    stage.innerHTML = `<article class="qbox" data-type="${esc(q.type)}">
      <div class="qno"><b>${i + 1}.</b><span class="qtag">${esc(q.tag)}</span><span class="qwhere">${esc(q.region)} · ${esc(q.leafname)}</span></div>
      <p class="qtext">${esc(q.prompt)}</p>${quote}
      <ol class="opts">${q.options.map((o, j) => `<li><button class="opt" data-j="${j}"><span class="on">${NUM[j]}</span>${esc(o)}</button></li>`).join("")}</ol>
      <div class="kaisetsu" hidden></div></article>`;
    stage.querySelectorAll(".opt").forEach((b) => b.addEventListener("click", () => mark(+b.dataset.j)));
    if (i > 0) $(".qtext", stage).focus?.();
  }

  function mark(j) {
    const q = SET.questions[i];
    if (picks[i] !== undefined) return;
    picks[i] = j;
    const ok = j === q.answer;
    const li = omr.querySelector(`li[data-k="${i}"]`);
    li.querySelector(`.bub[data-j="${j}"]`).classList.add("fill");
    li.classList.add(ok ? "right" : "wrong");
    stage.querySelectorAll(".opt").forEach((b) => {
      const k = +b.dataset.j;
      b.disabled = true;
      if (k === q.answer) b.classList.add("ans");
      if (k === j && !ok) b.classList.add("miss");
      // 보기마다 GenRank.com 원자료
      if (q.olinks && q.olinks[k]) b.insertAdjacentHTML("afterend", `<a class="olink" href="${esc(q.olinks[k])}" target="_blank" rel="noopener" aria-label="${esc(q.options[k])} GenRank.com 원자료">원자료 ↗</a>`);
    });
    $(".qbox", stage).classList.add(ok ? "is-right" : "is-wrong");
    const rq = q.reveal_quote ? `<figure class="jimun"><figcaption>${esc(q.reveal_quote[0])}의 이번 주 답변</figcaption><blockquote>${esc(q.reveal_quote[1])}</blockquote></figure>` : "";
    const ks = $(".kaisetsu", stage);
    ks.hidden = false;
    ks.innerHTML = `<p class="verdict-line">${ok ? "맞혔습니다" : "틀렸습니다"} — 정답 ${NUM[q.answer]} ${esc(q.options[q.answer])}</p>
      <p>${esc(q.explain)}</p>${rq}
      ${q.shop ? `<p class="shop-act"><b>${esc(q.shop.name)}</b> 가 보기: <a class="btn" href="${esc(q.shop.naver)}" target="_blank" rel="noopener">네이버 지도</a> <a class="btn" href="${esc(q.shop.kakao)}" target="_blank" rel="noopener">카카오맵</a> <a href="${esc(q.shop.gr)}" target="_blank" rel="noopener">GenRank.com 가게 원자료 ↗</a></p>` : ""}
      <p class="ev">근거: ${q.links.map(([t, u]) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(t)} ↗</a>`).join(" · ")}<br>
      출처: GenRank.com · ${esc(fmt(q.week))} 주 측정 · 방법론 v${esc(q.mv)} · 질문 “<a href="${esc(q.src)}" target="_blank" rel="noopener">${esc(q.ask)}</a>”</p>
      <div class="next-row"><button class="btn-primary next">${i + 1 < SET.questions.length ? "다음 문항" : "성적 확인"}</button>
      <a class="btn" href="r/${esc(q.rslug)}/${esc(q.leaf)}/">${esc(q.region)} ${esc(q.leafname)} 이번 주 결과</a></div>`;
    $(".next", ks).addEventListener("click", () => { i++; i < SET.questions.length ? ask() : report(); window.scrollTo({ top: $("#sheet").offsetTop - 10, behavior: "smooth" }); });
    $(".next", ks).focus({ preventScroll: true });
  }

  function report() {
    const n = SET.questions.length;
    const score = SET.questions.reduce((s, q, k) => s + (picks[k] === q.answer ? 1 : 0), 0);
    const g = gradeOf(score, n);
    const h = store.get("mock.hist", {});
    (h[SET.round] ||= {})[SET.slug] = { score, n, region: SET.region, at: Date.now() };
    store.set("mock.hist", h);
    omr.querySelectorAll("li").forEach((li) => li.classList.remove("now"));
    const wrong = SET.questions.map((q, k) => [q, k]).filter(([q, k]) => picks[k] !== q.answer);
    const next = addDays(SET.week, 8);
    const one = FACTS && FACTS.recommended ? (FACTS.one * 100 / FACTS.recommended).toFixed(1) : null;
    const slug = SET.slug;
    stage.innerHTML = `<article class="seongjeok">
      <div class="sj-head"><span>제${SET.round}회 동네 AI 모의고사 성적통지표</span><span>${esc(fmt(SET.week))} 주 측정</span></div>
      <table class="sj"><thead><tr><th>응시 지역</th><th>영역</th><th>원점수</th><th>등급</th></tr></thead>
      <tbody><tr><td>${esc(SET.region)}</td><td>생활 추천</td><td><b>${score}</b> / ${n}</td><td class="grade"><b>${g[1]}</b>등급</td></tr></tbody></table>
      <p class="sj-title">“${esc(g[2])}”</p>
      ${SET.fact ? `<p class="sj-why">어렵게 느껴졌다면 정상입니다. 이번 주 ${esc(SET.region)}에서 AI가 추천한 가게 ${SET.fact.shops.toLocaleString()}곳 가운데 <b>${SET.fact.pct}%는 AI 한 곳에만</b> 나왔습니다${one ? `(전국 ${one}%)` : ""}. 손님이 어느 AI에 묻느냐에 따라 추천받는 가게가 달라집니다.</p>`
        : one ? `<p class="sj-why">어렵게 느껴졌다면 정상입니다. 이번 주 전국에서 AI가 추천한 가게의 <b>${one}%는 AI 한 곳에만</b> 나왔습니다. 손님이 어느 AI에 묻느냐에 따라 추천받는 가게가 달라집니다.</p>` : ""}
      ${courseHTML(SET.course, slug === "all")}
      ${wrong.length ? `<details class="odap"><summary>오답 노트 (${wrong.length}문항)</summary><ol>${wrong.map(([q, k]) => `<li><b>${k + 1}번</b> ${esc(q.prompt)}<br>정답: ${esc(q.options[q.answer])} — ${esc(q.explain)}</li>`).join("")}</ol></details>` : ""}
      <div class="next-row">
        <button class="btn-primary" id="card">성적표 이미지 저장</button>
        <button class="btn" id="share">친구에게 문제 보내기</button>
        <button class="btn" id="ics">다음 회차 알림(${esc(fmt(ymd(next)))})</button>
      </div>
      <div class="sj-more">
        <p><b>다음 할 일</b></p>
        <ul>
          <li>${slug === "all" ? "우리 동네 문제지로 다시 응시: 위 ‘응시 지역’에서 동네를 고르십시오." : `<a href="r/${esc(slug)}/">${esc(SET.region)} 업종별 이번 주 AI 추천 정리</a>`}</li>
          <li><a href="check/${slug === "all" ? "" : "?r=" + encodeURIComponent(slug)}">우리 가게는 AI가 고를까? — AI 노출 건강검진 받기</a></li>
          <li>제${SET.round + 1}회는 GenRank.com의 다음 주 측정으로 자동 출제됩니다(${esc(fmt(ymd(next)))} 이후).</li>
        </ul>
      </div></article>`;
    $("#card").addEventListener("click", () => saveCard(score, n, g));
    $("#share").addEventListener("click", async (e) => {
      const url = `${location.origin}${location.pathname}${slug === "all" ? "" : "?s=" + encodeURIComponent(slug)}`;
      const text = `제${SET.round}회 동네 AI 모의고사(${SET.region}) ${score}/${n}점, ${g[1]}등급. AI는 우리 동네 어디를 추천했을까? 출처: GenRank.com`;
      try { if (navigator.share) await navigator.share({ title: "동네 AI 모의고사", text, url }); else { await navigator.clipboard.writeText(`${text}\n${url}`); e.target.textContent = "링크를 복사했습니다"; } }
      catch (err) { /* 공유 취소 */ }
    });
    $("#ics").addEventListener("click", () => {
      const d = ymd(next).replace(/-/g, "");
      const ics = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//동네 AI 모의고사//KO", "BEGIN:VEVENT", `UID:${Date.now()}@genrank-ai-checkup`,
        `DTSTAMP:${new Date().toISOString().replace(/[-:]/g, "").slice(0, 15)}Z`, `DTSTART;TZID=Asia/Seoul:${d}T083000`, `DTEND;TZID=Asia/Seoul:${d}T084000`,
        `SUMMARY:동네 AI 모의고사 제${SET.round + 1}회`, "DESCRIPTION:이번 주 AI 추천 답변으로 새 문제가 나왔습니다. 출처: GenRank.com",
        `URL:${location.origin}${location.pathname}`, "END:VEVENT", "END:VCALENDAR"].join("\r\n");
      const a = document.createElement("a");
      a.download = "dongne-ai-mock.ics";
      a.href = URL.createObjectURL(new Blob([ics], { type: "text/calendar" }));
      a.click();
    });
    showRecord();
  }

  // 성적표 다음 할 일: 이번 주 AI 의견이 겹친 가게로 엮은 반나절 탐방 코스(지도 경로·일정)
  function courseHTML(c, isAll) {
    if (!c || !c.stops) return "";
    const sat = (() => { const t = addDays(SET.week, 1); while (t.getDay() !== 6) t.setDate(t.getDate() + 1); return t; })();
    return `<section class="sj-course" aria-label="동네 탐방 코스">
      <h3>${isAll ? `이번 주 AI 의견이 가장 많이 모인 동네, ${esc(c.region)}` : `${esc(c.region)}`} — AI가 함께 고른 반나절 코스</h3>
      <ol>${c.stops.map((st) => `<li><span class="c-t">${esc(st.when)} ${esc(st.label)}</span> <b>${esc(st.name)}</b> <small>${esc(st.leafname)} · AI ${st.of}곳 중 ${st.k}곳</small>
        <a href="${esc(st.naver)}" target="_blank" rel="noopener">지도</a></li>`).join("")}</ol>
      <div class="next-row"><a class="btn-primary btn-link" href="${esc(c.route)}" target="_blank" rel="noopener">걷는 경로 지도로 열기</a>
        <a class="btn" href="${esc(c.page)}course.ics" download>${sat.getMonth() + 1}월 ${sat.getDate()}일(토) 일정에 넣기</a>
        <a class="btn" href="${esc(c.page)}">코스 자세히</a></div></section>`;
  }

  function saveCard(score, n, g) {
    const W = 1080, H = 1350, c = document.createElement("canvas");
    c.width = W; c.height = H;
    const x = c.getContext("2d");
    const sans = '"Pretendard Variable", Pretendard, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif';
    const serif = '"Noto Serif KR", serif';
    x.fillStyle = "#f4f1e8"; x.fillRect(0, 0, W, H);
    x.fillStyle = "#fffdf6"; x.fillRect(60, 60, W - 120, H - 120);
    x.strokeStyle = "#e05a6f"; x.lineWidth = 3; x.strokeRect(84, 84, W - 168, H - 168);
    x.fillStyle = "#1b1f24"; x.textAlign = "center";
    x.font = `700 34px ${sans}`; x.fillText(`제${SET.round}회 동네 AI 모의고사`, W / 2, 190);
    x.font = `900 76px ${serif}`; x.fillText("성 적 통 지 표", W / 2, 290);
    x.font = `500 32px ${sans}`; x.fillStyle = "#5b6470"; x.fillText(`${SET.region} · 생활 추천 영역 · ${fmt(SET.week)} 주 측정`, W / 2, 350);
    x.fillStyle = "#1b1f24"; x.font = `900 220px ${serif}`; x.fillText(`${g[1]}`, W / 2 - 40, 640);
    x.font = `800 64px ${sans}`; x.fillText("등급", W / 2 + 130, 640);
    x.save(); x.strokeStyle = "#d0021b"; x.lineWidth = 12; x.beginPath(); x.ellipse(W / 2 - 40, 570, 150, 130, -0.15, 0, Math.PI * 2); x.stroke(); x.restore();
    x.font = `700 48px ${sans}`; x.fillText(`원점수 ${score} / ${n}`, W / 2, 790);
    x.fillStyle = "#d0021b"; x.font = `800 46px ${sans}`; x.fillText(`“${g[2]}”`, W / 2, 880);
    const bw = 110, gap = 22, x0 = W / 2 - (n * bw + (n - 1) * gap) / 2;
    SET.questions.forEach((q, k) => {
      const ok = picks[k] === q.answer, cx = x0 + k * (bw + gap) + bw / 2;
      x.strokeStyle = "#e05a6f"; x.lineWidth = 3; x.strokeRect(cx - bw / 2, 950, bw, 120);
      x.fillStyle = "#1b1f24"; x.font = `700 36px ${sans}`; x.fillText(String(k + 1), cx, 1000);
      x.strokeStyle = "#d0021b"; x.lineWidth = 8; x.beginPath();
      if (ok) x.arc(cx, 1035, 24, 0, Math.PI * 2); else { x.moveTo(cx - 22, 1013); x.lineTo(cx + 22, 1057); }
      x.stroke();
    });
    x.fillStyle = "#1b1f24"; x.font = `600 34px ${sans}`; x.fillText("AI는 우리 동네 어디를 추천했을까? 너도 풀어 봐", W / 2, 1150);
    x.fillStyle = "#5b6470"; x.font = `500 26px ${sans}`; x.fillText("chadaeho.github.io/genrank-ai-checkup · 출처: GenRank.com", W / 2, 1210);
    const a = document.createElement("a");
    a.download = `ai-mock-${SET.round}-${SET.slug}.png`;
    a.href = c.toDataURL("image/png");
    a.click();
  }

  init();
})();
