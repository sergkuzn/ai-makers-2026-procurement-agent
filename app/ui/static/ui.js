/* Live dashboard: reads /api/stream (Server-Sent Events of every events.jsonl line in a run)
   and draws the workflow graph, the calls as text, the plans and an activity feed.
   One queue keeps everything in event order; replayed calls are paced so they read like a
   conversation, a page opened on a finished run renders at once. */
(function () {
  "use strict";

  // ---- Strings (DE default, EN via the .lang switch) ---------------------------------------
  const STR = {
    de: {
      connecting: "Verbinde…", live: "Live", offline: "Getrennt",
      stage1: "Lieferanten finden", stage2: "Lieferanten anrufen", stage3: "Planen & freigeben",
      understand: "Anfrage verstehen", intake: "Mandat bestätigen", research: "Recherche",
      select: "Auswahl", confirm_calls: "Anrufe freigeben", calls: "Anrufe",
      extract: "Angebote auslesen", plan: "Pläne bauen", approval: "Freigabe", draft_po: "Bestellentwurf",
      waiting: "wartet auf Käufer", error: "Fehler", running: "läuft",
      pending: "ausstehend", calling: "im Gespräch", done: "beendet",
      voice: "Sprache", text: "Text", replay: "aus Cache",
      within: "im Mandat", partial: "Teilmenge", escalate: "eskalieren",
      accept: "annehmen", counter: "nachverhandeln",
      buyer: "Käufer-Agent", supplier: "Lieferant", checked: "check_offer",
      interrupted: "unterbrochen", corrected: "gekürzt",
      noCall: "Wählen Sie links einen Anruf.", recommended: "Empfohlen",
      days: "Tage", score: "Score", approved: "freigegeben", rejected: "abgelehnt",
      decide: "Entscheidung nötig", inTime: "rechtzeitig", per: "/Stk.",
      plansOf: "Pläne", callsOf: "von", ready: "bereit",
      stopped: "gestoppt", noCalls: "Noch keine Anrufe in diesem Lauf.",
      noPlans: "Erscheinen, sobald der Plan-Schritt fertig ist.",
    },
    en: {
      connecting: "Connecting…", live: "Live", offline: "Disconnected",
      stage1: "Find suppliers", stage2: "Call suppliers", stage3: "Plan & approve",
      understand: "Understand request", intake: "Confirm mandate", research: "Research",
      select: "Select", confirm_calls: "Approve calls", calls: "Calls",
      extract: "Read offers", plan: "Build plans", approval: "Approval", draft_po: "Draft PO",
      waiting: "waiting for buyer", error: "error", running: "running",
      pending: "pending", calling: "on the call", done: "finished",
      voice: "voice", text: "text", replay: "from cache",
      within: "within mandate", partial: "partial qty", escalate: "escalate",
      accept: "accept", counter: "counter",
      buyer: "Buyer agent", supplier: "Supplier", checked: "check_offer",
      interrupted: "interrupted", corrected: "trimmed",
      noCall: "Pick a call on the left.", recommended: "Recommended",
      days: "days", score: "score", approved: "approved", rejected: "rejected",
      decide: "needs decision", inTime: "in time", per: "/unit",
      plansOf: "plans", callsOf: "of", ready: "ready",
      stopped: "stopped", noCalls: "No calls in this run yet.",
      noPlans: "Appear once the plan step is done.",
    },
  };
  let lang = new URLSearchParams(location.search).get("lang") === "en" ? "en" : "de";
  const T = (k) => STR[lang][k] ?? k;

  const STAGES = [
    { key: "stage1", nodes: ["understand", "intake", "research", "select"] },
    { key: "stage2", nodes: ["confirm_calls", "calls", "extract"] },
    { key: "stage3", nodes: ["plan", "approval", "draft_po"] },
  ];
  const ALL_NODES = STAGES.flatMap((s) => s.nodes);

  // ---- State -------------------------------------------------------------------------------
  let S;
  function reset(run) {
    S = { run, nodes: {}, calls: {}, order: [], selected: null, pinned: false,
          plans: null, recommended: null, approval: null, feed: [], speaking: {}, stopped: false };
    ALL_NODES.forEach((n) => (S.nodes[n] = { status: "idle", text: "", runs: 0 }));
  }
  reset(null);

  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  };
  const eur = (v) => v == null ? "–" : "€" + Number(v).toLocaleString(lang === "de" ? "de-DE" : "en-GB",
    { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const nameOf = (id) => (Object.values(S.calls).find((c) => c.candidate === id) || {}).name || id;
  const pill = (tone, text, dot) => el("span", `pill ${tone}${dot ? " dot" : ""}`, text);
  const STATUS_TONE = { within: "p-ok", partial: "p-warn", escalate: "p-bad",
                        accept: "p-ok", counter: "p-cyan" };

  // ---- Event handling ----------------------------------------------------------------------
  function call(persona) {
    if (!S.calls[persona]) {
      S.calls[persona] = { persona, name: persona, candidate: "", mode: null, replay: false,
                           status: "pending", result: null, items: [] };
      S.order.push(persona);
    }
    return S.calls[persona];
  }

  function handle(file, ev) {
    if (file === "events.jsonl") return handleRun(ev);
    const m = file.match(/^calls\/([^/]+)\//);
    if (m) return handleCall(call(m[1]), ev);
  }

  function handleRun(ev) {
    if (ev.source === "bot" && ev.kind === "stopped") {
      S.stopped = true;
      ALL_NODES.forEach((k) => { const n = S.nodes[k];
        if (n.status === "active" || n.status === "waiting") n.status = "stopped"; });
      S.order.forEach((p) => S.calls[p].status === "calling" && (S.calls[p].status = "done"));
      feed("bot", "⏹ " + (ev.text || T("stopped")), ev.ts);
      return;
    }
    if (S.stopped) return;
    if (ev.source === "graph" && ev.kind === "node") {
      const n = S.nodes[ev.node];
      if (!n) return;
      if (ev.status === "start" && n.status !== "waiting") n.runs += 1;
      if (ev.status === "start") n.text = "";
      n.status = { start: "active", done: "done", waiting: "waiting", error: "error" }[ev.status] || n.status;
      if (ev.text && ev.status !== "start") n.text = ev.text;
      if (ev.called) ev.called.forEach((c) => {
        const k = call(c.persona_id); k.name = c.name; k.candidate = c.candidate_id;
      });
      if (ev.node === "calls" && ev.status === "start")
        S.order.forEach((p) => S.calls[p].status === "done" || (S.calls[p].status = "pending"));
      if (ev.node === "calls" && ev.status === "done")
        S.order.forEach((p) => (S.calls[p].status = "done"));
      if (ev.results) ev.results.forEach((r) => (call(r.persona_id).result = r));
      if (ev.plans) { S.plans = ev.plans; S.recommended = ev.recommended; }
      if (ev.node === "approval" && ev.status === "done") S.approval = ev.text;
      if (ev.node === "understand" && ev.status === "start") {
        // A re-read after a correction re-opens the later stages.
        ALL_NODES.slice(1).forEach((k) => (S.nodes[k].status = "idle"));
      }
      if (ev.status !== "start") feed("graph", `${T(ev.node)} · ${ev.text || ev.status}`, ev.ts);
      return;
    }
    if (["reasoning", "result", "warning"].includes(ev.kind) || ev.kind === "session")
      feed(ev.source, ev.text, ev.ts);
  }

  function handleCall(c, ev) {
    // Calls run one after another: the first event of a call ends the one before.
    if (c.status === "pending")
      S.order.forEach((p) => S.calls[p] !== c && S.calls[p].status === "calling" && (S.calls[p].status = "done"));
    if (ev.kind === "session") {
      const t = ev.text || "";
      const who = t.match(/^buyer → (.+?) \((supplier_\w+)\)/);
      if (who) c.name = who[1];
      if (ev.replay) { c.replay = true; c.mode = "replay"; }
      else if (/text mode/.test(t)) c.mode = c.mode || "text";
      else if (/^connected conv_|audio out/.test(t)) c.mode = "voice";
      if (ev.source !== "extract") {
        if (c.status === "pending") c.status = "calling";
        if (/hung up|ended|turns, files in/.test(t)) c.status = "done";
      }
      if (ev.source === "extract") feed("extract", t, ev.ts);
      else if (!/^connected|audio out|record saved/.test(t) && !(c.replay && !ev.replay && who)) c.items.push({ type: "sys", text: shortSys(t) });
      return;
    }
    if (c.status === "pending") c.status = "calling";
    if (ev.source === "extract") { if (ev.kind === "reasoning") feed("extract", ev.text, ev.ts); return; }
    const role = ev.source === "supplier" ? "supplier" : ev.source === "buyer" ? "buyer" : null;
    switch (ev.kind) {
      case "said":
        if (role) { c.items.push({ type: "msg", role, text: ev.text }); speak(role, ev.text); }
        break;
      case "corrected": {
        const last = [...c.items].reverse().find((i) => i.type === "msg" && i.role === role);
        if (last) { last.text = ev.text; last.cut = true; }
        break;
      }
      case "interrupted": {
        const last = [...c.items].reverse().find((i) => i.type === "msg" && i.role === role);
        if (last) last.interrupted = true;
        break;
      }
      case "reasoning":
        if (role === "buyer") c.items.push({ type: "think", text: ev.text });
        break;
      case "tool_call":
        if (ev.tool === "end_call" || ev.tool === "final_result") break;
        c.items.push({ type: "tool", tool: ev.tool, args: ev.args, text: ev.text });
        break;
      case "tool_result": {
        const tool = [...c.items].reverse().find((i) => i.type === "tool" && !i.result);
        const body = (ev.text || "").replace(/^[\w_]+ → /, "");
        let parsed = null;
        try { parsed = JSON.parse(body); } catch (_) { /* plain text */ }
        if (tool) tool.result = parsed || { reason: body };
        break;
      }
      case "warning":
        c.items.push({ type: "sys", text: "⚠ " + ev.text });
        break;
    }
  }

  const shortSys = (t) => t.replace(/, logs in .*$/, "").replace(/, files in .*$/, "");

  function speak(role, text) {
    clearTimeout(S.speaking[role]);
    const other = role === "buyer" ? "supplier" : "buyer";
    clearTimeout(S.speaking[other]); S.speaking[other] = null;
    const ms = Math.min(8000, Math.max(1200, (text || "").length * 55));
    S.speaking[role] = setTimeout(() => { S.speaking[role] = null; renderSpeakers(); }, ms);
  }

  function feed(source, text, ts) {
    if (!text || (S.feed[0] && S.feed[0].text === text)) return;
    S.feed.unshift({ source, text: text.length > 400 ? text.slice(0, 399) + "…" : text, ts });
    S.feed.length = Math.min(S.feed.length, 80);
  }

  // ---- Rendering ---------------------------------------------------------------------------
  const ARROW = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>';

  function renderFlow() {
    const flow = $("flow");
    flow.textContent = "";
    STAGES.forEach((stage, si) => {
      const states = stage.nodes.map((n) => S.nodes[n].status);
      const box = el("div", "stage");
      if (states.some((s) => s === "active" || s === "waiting")) box.classList.add("live");
      else if (states.every((s) => s === "done")) box.classList.add("done");
      box.append(el("p", "eyebrow", `${si + 1} · ${T(stage.key)}`));
      const ul = el("ol", "nodes");
      stage.nodes.forEach((name, i) => {
        const n = S.nodes[name];
        const li = el("li", `node ${n.status}`);
        const mark = { done: "✓", waiting: "!", error: "×", stopped: "■" }[n.status] || String(ALL_NODES.indexOf(name) + 1);
        li.append(el("span", "dotc", mark));
        const lbl = el("div", "lbl", T(name));
        if (n.status === "waiting") lbl.append(pill("p-warn", T("waiting"), true));
        if (n.status === "active") lbl.append(pill("p-cyan", T("running"), true));
        if (n.status === "error") lbl.append(pill("p-bad", T("error"), true));
        if (n.status === "stopped") lbl.append(pill("p-bad", T("stopped")));
        if (n.runs > 1) lbl.append(pill("p-grey", `×${n.runs}`));
        li.append(lbl);
        if (n.text) li.append(el("div", "sum", n.text));
        if (name === "calls" && S.order.length) {
          const sub = el("div", "sub");
          S.order.forEach((p) => {
            const c = S.calls[p];
            const tone = c.status === "calling" ? "p-cyan" : c.status === "done" ? "p-ok" : "p-grey";
            sub.append(pill(tone, p.replace("supplier_", "").toUpperCase(), c.status === "calling"));
          });
          li.append(sub);
        }
        ul.append(li);
      });
      box.append(ul);
      flow.append(box);
      if (si < STAGES.length - 1) {
        const a = el("div", "stage-arrow"); a.innerHTML = ARROW; flow.append(a);
      }
    });
  }

  function renderKpis() {
    const calls = S.order.map((p) => S.calls[p]);
    const done = calls.filter((c) => c.status === "done").length;
    $("k-calls").textContent = calls.length ? `${done}/${calls.length}` : "–";
    $("k-calls-sub").textContent = calls.some((c) => c.status === "calling")
      ? T("calling") + ": " + calls.find((c) => c.status === "calling").name : "";
    const results = calls.map((c) => c.result).filter(Boolean);
    $("k-within").textContent = results.length
      ? String(results.filter((r) => r.mandate_status !== "escalate").length) : "–";
    $("k-within-sub").textContent = results.length ? `${T("callsOf")} ${results.length}` : "";
    const best = S.plans && S.plans.length ? S.plans[S.recommended ?? 0] : null;
    $("k-best").textContent = best ? eur(best.landed_total) : "–";
    $("k-best-sub").textContent = best ? `${best.suppliers.map(nameOf).join(" + ")} · ${best.lead_time_days} ${T("days")}` : "";
  }

  function renderCallList() {
    const list = $("call-list");
    list.textContent = "";
    if (!S.order.length) {
      const e = el("div", "empty small"); e.append(el("p", null, T("noCalls"))); list.append(e);
      return;
    }
    S.order.forEach((p) => {
      const c = S.calls[p];
      const b = el("button", "callcard" + (S.selected === p ? " on" : ""));
      b.type = "button";
      b.append(el("span", "nm", c.name));
      const row = el("div", "hstack");
      row.append(pill(c.status === "calling" ? "p-cyan" : c.status === "done" ? "p-ok" : "p-grey",
        T(c.status), c.status === "calling"));
      if (c.mode) row.append(pill("p-grey", T(c.mode)));
      if (c.result) row.append(pill(STATUS_TONE[c.result.mandate_status] || "p-grey", T(c.result.mandate_status), true));
      b.append(row);
      if (c.result && c.result.unit_price_final != null)
        b.append(el("span", "small mute", `${eur(c.result.unit_price_final)}${T("per")} · ` +
          `${c.result.lead_time_days ?? "–"} ${T("days")}` +
          (c.result.max_qty_in_time != null ? ` · ${c.result.max_qty_in_time} ${T("inTime")}` : "")));
      b.addEventListener("click", () => { S.selected = p; S.pinned = true; render(); });
      list.append(b);
    });
  }

  function renderConvo() {
    const c = S.selected && S.calls[S.selected];
    const box = $("transcript");
    $("convo-title").textContent = c ? c.name : "–";
    $("convo-av").textContent = c ? c.persona.replace("supplier_", "").toUpperCase() : "–";
    $("convo-sub").textContent = c ? `${c.candidate || ""} · ${c.persona}` : T("noCall");
    const pills = $("convo-pills"); pills.textContent = "";
    if (c) {
      if (c.mode) pills.append(pill("p-grey", T(c.mode)));
      pills.append(pill(c.status === "calling" ? "p-cyan" : c.status === "done" ? "p-ok" : "p-grey",
        T(c.status), c.status === "calling"));
    }
    const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 60;
    box.textContent = "";
    if (!c) return;
    c.items.forEach((it) => box.append(renderItem(it, c)));
    if (atBottom || !S.pinned) box.scrollTop = box.scrollHeight;
  }

  function renderItem(it, c) {
    if (it.type === "msg") {
      const m = el("div", `msg ${it.role}`);
      m.append(el("span", "who", it.role === "buyer" ? T("buyer") : c.name));
      m.append(el("div", "bub", it.text));
      if (it.cut || it.interrupted) m.append(el("span", "cut", it.interrupted ? T("interrupted") : T("corrected")));
      return m;
    }
    if (it.type === "think") return el("div", "think", "🧠 " + it.text.replace(/\*\*/g, ""));
    if (it.type === "sys") return el("div", "sys", it.text);
    // tool call + result
    const t = el("div", "tool");
    const a = it.args || {};
    const args = it.tool === "check_offer"
      ? [a.qty && `${a.qty} × ${eur(a.unit_price)}`, a.lead_time_days != null && `${a.lead_time_days} ${T("days")}`,
         a.shipping_cost != null && `+${eur(a.shipping_cost)}`, a.payment_terms].filter(Boolean).join(" · ")
      : (it.text || "").replace(/^[\w_]+\(/, "").replace(/\)$/, "");
    t.append(el("div", "tok mono", `🔧 ${it.tool}(${args})`));
    if (it.result) {
      const r = el("div", "hstack");
      if (it.result.decision) r.append(pill(STATUS_TONE[it.result.decision] || "p-grey", T(it.result.decision), true));
      if (it.result.landed_total != null) r.append(el("span", "small", `landed ${eur(it.result.landed_total)}`));
      if (it.result.reason) r.append(el("span", "small mute", it.result.reason));
      t.append(r);
    }
    return t;
  }

  function renderSpeakers() {
    $("spk-buyer").classList.toggle("on", !!S.speaking.buyer);
    $("spk-supplier").classList.toggle("on", !!S.speaking.supplier);
  }

  function renderPlans() {
    const box = $("plans");
    const state = $("plan-state");
    box.textContent = "";
    if (!S.plans) {
      state.className = "pill " + (S.stopped ? "p-bad" : "p-grey");
      state.textContent = T(S.stopped ? "stopped" : "pending");
      box.append(el("p", "small mute", T("noPlans")));
      return;
    }
    state.className = "pill " + (S.approval ? (S.approval.startsWith("approved") ? "p-ok" : "p-bad") : S.stopped ? "p-bad" : "p-cyan") + " dot";
    state.textContent = S.approval ? T(S.approval.startsWith("approved") ? "approved" : "rejected") : T(S.stopped ? "stopped" : "waiting");
    if (!S.plans.length) box.append(el("p", "small mute", T("decide")));
    S.plans.forEach((p, i) => {
      const d = el("div", "plan" + (i === S.recommended ? " best" : ""));
      const top = el("div", "between");
      top.append(el("b", "num", eur(p.landed_total)));
      if (i === S.recommended) top.append(pill("p-ok", T("recommended"), true));
      d.append(top);
      d.append(el("span", "small mute", `${p.suppliers.map(nameOf).join(" + ")} · ${p.lead_time_days} ${T("days")} · ${T("score")} ${p.score}`));
      box.append(d);
    });
  }

  function renderFeed() {
    const box = $("feed"); box.textContent = "";
    S.feed.slice(0, 40).forEach((f) => {
      const it = el("div", "it");
      it.append(pill(f.source === "graph" ? "p-cyan" : "p-grey", f.source));
      it.append(el("div", "txt", f.text.replace(/\*\*/g, "")));
      box.append(it);
    });
  }

  function render() {
    // Follow the call being spoken unless the user picked one.
    if (!S.pinned) {
      const live = S.order.filter((p) => S.calls[p].status === "calling").pop();
      S.selected = live || S.selected || S.order[S.order.length - 1] || null;
    }
    $("run-name").textContent = (S.run || "–") + (S.stopped ? " · " + T("stopped") : "");
    renderFlow(); renderKpis(); renderCallList(); renderConvo(); renderSpeakers(); renderPlans(); renderFeed();
  }

  // ---- Queue + stream ----------------------------------------------------------------------
  const queue = [];
  let instantUntil = 0, timer = null, dirty = false;

  function delayFor(item) {
    if (Date.now() < instantUntil || queue.length > 150) return 0;
    const k = item.ev.kind;
    if (!item.file.startsWith("calls/")) return 0;
    return k === "said" ? 700 : k === "reasoning" || k === "tool_call" || k === "tool_result" ? 300 : 0;
  }

  function pump() {
    timer = null;
    while (queue.length) {
      const item = queue.shift();
      handle(item.file, item.ev);
      dirty = true;
      const d = delayFor(item);
      if (d) { render(); dirty = false; timer = setTimeout(pump, d); return; }
    }
    if (dirty) { render(); dirty = false; }
  }

  let es = null;
  function connect(run) {
    if (es) es.close();
    setConn("p-grey", "connecting");
    es = new EventSource("/api/stream" + (run ? "?run=" + encodeURIComponent(run) : ""));
    es.onopen = () => setConn("p-ok", "live");
    es.onerror = () => setConn("p-bad", "offline");
    es.addEventListener("run", (e) => {
      const d = JSON.parse(e.data);
      queue.length = 0; clearTimeout(timer); timer = null;
      reset(d.run);
      instantUntil = Date.now() + 800;  // the backlog of a run already under way renders at once
      render(); loadRuns();
    });
    es.addEventListener("ev", (e) => {
      queue.push(JSON.parse(e.data));
      if (!timer) timer = setTimeout(pump, 0);
    });
  }

  let connKey = "connecting", connTone = "p-grey";
  function setConn(tone, key) {
    connTone = tone; connKey = key;
    const c = $("conn"); c.className = `pill ${tone} dot`; c.textContent = T(key);
  }

  async function loadRuns() {
    const sel = $("run-select");
    const { runs } = await (await fetch("/api/runs")).json();
    const keep = sel.value;
    [...sel.options].slice(1).forEach((o) => o.remove());
    runs.forEach((r) => { const o = el("option", null, r); o.value = r; sel.append(o); });
    sel.value = keep;
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("run-select").addEventListener("change", (e) => connect(e.target.value || null));
    $("show-thinking").addEventListener("change", (e) =>
      $("transcript").classList.toggle("hide-thinking", !e.target.checked));
    // lang.js swaps the static strings; the drawn parts follow here.
    const relang = (l) => { lang = l; setConn(connTone, connKey); render(); };
    document.addEventListener("click", (e) => {
      const a = e.target.closest(".lang [data-lang]");
      if (a) relang(a.dataset.lang);
    });
    if (lang === "en") { window.setLang("en"); relang("en"); }
    loadRuns(); connect(null); render();
  });
})();
