"""Telegram bot (D12): intake, status and approval for the pipeline graph.

    uv run python -m app.bot

Long polling, so no public URL; run it on one laptop only. Only TELEGRAM_BUYER_CHAT_ID is
served. Flow: the buyer's free text starts a run → the mandate as Must / Prefer / We assumed,
then one question per conflict, asked in turn, whose last answer starts the run (no conflicts:
Start / Cancel on the mandate; a text reply instead is a correction and re-reads the request)
→ call list (Go/Stop only if `confirm_before_calls`) → progress per stage → recommendation
with Approve/Reject buttons → the draft PO(s) as files.
The graph runs in a worker thread; its interrupts become the messages with buttons here.
"""

from __future__ import annotations

import asyncio
import html
import logging
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from dotenv import load_dotenv
from langgraph.types import Command
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputFile, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.calls.replay import call_origin, research_origin
from app.config import load_config
from app.contracts import HARD_FIELDS, Mandate, Origin, Recommendation, Shortlist
from app.domain.rule_files import load_sourcing_rules
from app.infra.events import append_event
from app.infra.observability import setup_logfire
from app.paths import RUNS_DIR
from app.pipeline.graph import build_graph, make_checkpointer
from app.state import PipelineState, Question

if TYPE_CHECKING:
    from langchain_core.runnables import RunnableConfig

log = logging.getLogger("bot")

LABELS = {
    "item_spec": "Item",
    "qty": "Quantity",
    "ship_to": "Ship to",
    "must_have_certificates": "Certificates",
    "nice_to_have_certificates": "Nice-to-have certificates",
    "min_split_qty": "Min. split quantity",
    "max_unit_net": "Max price/unit",
    "max_total_incl_shipping": "Max budget incl. shipping",
    "target_unit_net": "Target price/unit",
    "max_lead_time_days": "Delivery within (days)",
    "preferred_lead_time_days": "Preferred delivery (days)",
    "min_payment_terms": "Min. payment terms",
    "prepayment_allowed": "Prepayment allowed",
    "preferred_payment_terms": "Preferred payment terms",
    "allowed_regions": "Only regions",
    "excluded_regions": "Never regions",
    "preferred_regions": "Preferred regions",
    "excluded_supplier_types": "Excluded supplier types",
    "preferred_supplier_types": "Preferred supplier types",
    "allow_split": "Split order allowed",
    "max_suppliers": "Max suppliers",
}
STAGE_TEXT = {
    "understand": "🧠 Request read",
    "research": "🔎 Research done",
    "select": "🎯 Suppliers selected",
    "calls": "📞 Calls done",
    "extract": "📝 Call results extracted",
    "plan": "📊 Plans built",
}


def esc(x: object) -> str:
    return html.escape(str(x))


def show_value(value: Any) -> str:  # noqa: ANN401 - any mandate value
    if isinstance(value, list):
        return ", ".join(str(getattr(v, "value", v)) for v in value) or "none"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if hasattr(value, "text") and value.text:
        return str(value.text)
    if isinstance(value, float):
        return f"€{value:,.2f}"
    return str(value)


# --- Message texts ------------------------------------------------------------------------------


def mandate_text(m: Mandate) -> str:
    must: list[str] = []
    prefer: list[str] = []
    assumed: list[str] = []
    reasons = {r.id: r.reason for r in load_sourcing_rules().root}
    for name, label in LABELS.items():
        value = getattr(m, name)
        if value in (None, []) or name in ("item_spec", "qty"):
            continue
        entry = m.provenance.get(name)
        line = f"• {esc(label)}: <b>{esc(show_value(value))}</b>"
        if entry is None or entry.origin is Origin.STATED:
            (must if name in HARD_FIELDS else prefer).append(line)
        elif entry.origin is Origin.DEFAULT:
            source = "category" if "categories/" in entry.evidence else "company policy"
            assumed.append(f"{line} <i>({source})</i>")
        else:
            why = reasons.get(entry.evidence, entry.evidence)
            assumed.append(f"{line} <i>(inferred: {esc(why)})</i>")
    prio = [
        f"{k} {v}/3" for k, v in m.priorities.model_dump(exclude={"evidence"}).items() if v != 1
    ]
    parts = [
        "📋 <b>Procurement mandate</b>",
        f"<b>Request:</b> {m.qty} × {esc(m.item_spec)}",
        "",
        "<b>MUST</b> (break ⇒ exclude / escalate)",
        *must,
        "",
        "<b>PREFER</b> (scored)",
        *(prefer or ["• (nothing stated)"]),
        "",
        "<b>WE ASSUMED</b> (company policy and sourcing rules)",
        *assumed,
    ]
    if prio:
        parts += ["", f"<b>Priorities:</b> {esc(', '.join(prio))}"]
    if m.search_queries:
        parts += [f"<b>Extra searches:</b> {esc('; '.join(m.search_queries))}"]
    if m.open_questions:
        parts += ["", "<b>Open questions:</b>", *(f"• {esc(q)}" for q in m.open_questions)]
    if m.conflicts:
        n = len(m.conflicts)
        what = "one question" if n == 1 else f"{n} questions"
        parts += ["", f"⬇️ Answer {what} below to start, or reply with a correction."]
    else:
        parts += ["", "Tap <b>Start</b>, or reply with a correction."]
    return "\n".join(parts)


def conflict_text(m: Mandate, i: int) -> str:
    n = len(m.conflicts)
    head = "⚠️ <b>Your requirements clash</b>" + (f" ({i + 1}/{n})" if n > 1 else "")
    tail = "Pick one to start the search:" if i == n - 1 else "Pick one:"
    return f"{head}\n\n{esc(m.conflicts[i].explanation)}\n\n{tail}"


def conflict_buttons(m: Mandate, i: int) -> list[list[tuple[str, str]]]:
    rows = [[(r.label, f"c:{i}:{j}")] for j, r in enumerate(m.conflicts[i].resolutions)]
    return [*rows, [("✖️ Cancel", "m:no")]]


def selection_text(shortlist: Shortlist) -> str:
    names = {c.id: c.name for c in shortlist.candidates}
    sel = shortlist.selection
    if sel is None:
        return "No selection."
    lines = ["🎯 <b>Calling</b> (demo stand-in personas for these suppliers)"]
    lines += [f"• <b>{esc(names[c.candidate_id])}</b>: {esc(c.reason)}" for c in sel.called]
    if sel.reserves:
        lines += ["", "<b>Reserves</b>"]
        lines += [f"• {esc(names[r.candidate_id])}: {esc(r.reason)}" for r in sel.reserves]
    if sel.rejected:
        lines += ["", "<b>Not called</b>"]
        lines += [f"• {esc(names[r.candidate_id])}: {esc(r.reason)}" for r in sel.rejected]
    return "\n".join(lines)


def recommendation_text(rec: Recommendation, names: dict[str, str]) -> str:
    lines = ["🧾 <b>Recommendation</b>"]
    for i, p in enumerate(rec.plans):
        star = "★" if i == rec.recommended_plan_index else f"{i + 1}."
        who = " + ".join(
            f"{names.get(ln.candidate_id, ln.candidate_id)} {ln.qty}×€{ln.unit_price:.2f}"
            for ln in p.lines
        )
        lines.append(
            f"{star} <b>{esc(who)}</b>: €{p.landed_total:,.2f} landed, "
            f"{p.lead_time_days} days, score {p.total_score}"
        )
    if rec.needs_decision:
        lines += ["", "⚖️ <b>Needs your decision</b>"]
        lines += [f"• {esc(nd.reason)}" for nd in rec.needs_decision]
    if rec.gaps:
        lines += ["", "❔ <b>Open points</b>", *(f"• {esc(g)}" for g in rec.gaps[:6])]
    lines += ["", esc(rec.reasoning)]
    return "\n".join(lines)[:4000]


# --- One run ------------------------------------------------------------------------------------


@dataclass
class Run:
    graph: Any
    config: RunnableConfig
    run_dir: str
    question: dict[str, Any] | None = None
    choices: dict[int, str] = field(default_factory=dict)  # conflict index → chosen label
    busy: bool = False


class Bot:
    def __init__(self, chat_id: int) -> None:
        self.chat_id = chat_id
        self.run: Run | None = None
        self.fresh_dir: str | None = None  # opened by /start, used by the next request
        self.app_config = load_config()

    # Run folders: the live UI (app.ui) follows the newest one ---------------------------------

    @staticmethod
    def new_run_dir() -> str:
        return str(RUNS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-tg")

    def open_fresh_dir(self) -> None:
        """An empty run folder, so the dashboard switches to a clean board right away."""
        self.fresh_dir = self.new_run_dir()
        append_event(
            Path(self.fresh_dir) / "events.jsonl", "bot", "session", text="waiting for a request"
        )

    def stop_run(self, reason: str) -> None:
        """Forget the current run and mark it stopped in its log, for the dashboard."""
        if self.run is not None:
            append_event(Path(self.run.run_dir) / "events.jsonl", "bot", "stopped", text=reason)
        self.run = None

    # Sending -------------------------------------------------------------------------------

    async def say(
        self,
        ctx: ContextTypes.DEFAULT_TYPE,
        text: str,
        buttons: list[list[tuple[str, str]]] | None = None,
    ) -> None:
        markup = (
            InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton(label, callback_data=data) for label, data in row]
                    for row in buttons
                ]
            )
            if buttons
            else None
        )
        log.info("→ %s", text.split("\n", 1)[0][:100])
        await ctx.bot.send_message(
            self.chat_id, text, parse_mode=ParseMode.HTML, reply_markup=markup
        )

    # Driving the graph ---------------------------------------------------------------------

    async def drive(
        self, ctx: ContextTypes.DEFAULT_TYPE, inputs: PipelineState | Command[Any]
    ) -> None:
        run = self.run
        assert run is not None
        run.busy, run.question = True, None
        loop = asyncio.get_running_loop()

        def work() -> None:
            for chunk in run.graph.stream(inputs, run.config, stream_mode="updates"):
                for node, update in chunk.items():
                    if node == "__interrupt__":
                        continue
                    coro = self.progress(ctx, node, update or {})
                    asyncio.run_coroutine_threadsafe(coro, loop).result()

        try:
            await asyncio.to_thread(work)
        except Exception as e:  # noqa: BLE001 - tell the buyer instead of dying silently
            if self.run is run:
                await self.say(ctx, f"❌ The run failed: {esc(e)}")
                self.run = None
            return
        finally:
            run.busy = False
        if self.run is not run:
            return  # /stop or /start came during the step: ask nothing more
        snapshot = run.graph.get_state(run.config)
        if snapshot.next:
            question: dict[str, Any] = snapshot.interrupts[0].value
            run.question = question
            await self.ask(ctx, question)
        else:
            await self.finish(ctx, snapshot.values)

    async def progress(
        self, ctx: ContextTypes.DEFAULT_TYPE, node: str, update: dict[str, Any]
    ) -> None:
        if stopped := update.get("stopped"):
            await self.say(ctx, f"⏹ {esc(stopped)}")
        elif node == "select" and (sl := update.get("shortlist")):
            await self.say(ctx, selection_text(sl))
        elif node == "research" and (sl := update.get("shortlist")):
            await self.say(
                ctx,
                f"🔎 Research done: {len(sl.candidates)} candidates, {esc(research_origin(sl))}",
            )
        elif node == "calls":
            ts = update.get("transcripts", [])
            calls = ", ".join(f"{t.persona_id} {call_origin(t)}" for t in ts)
            await self.say(ctx, f"📞 {len(ts)} calls done ({calls})")
        elif node == "extract":
            rs = update.get("call_results", [])
            await self.say(
                ctx, "📝 " + "; ".join(f"{r.candidate_id}: {r.mandate_status.value}" for r in rs)
            )
        elif node == "confirm_calls" and not self.app_config.confirm_before_calls:
            await self.say(ctx, "📞 Calling now… (/stop to abort after this run's current step)")
        elif node in STAGE_TEXT and node not in ("understand",):
            await self.say(ctx, STAGE_TEXT[node])

    async def ask(self, ctx: ContextTypes.DEFAULT_TYPE, q: dict[str, Any]) -> None:
        kind = Question(q["question"])
        if kind is Question.CONFIRM_MANDATE:
            m = Mandate.model_validate(q["mandate"])
            if self.run:
                self.run.choices.clear()  # a correction re-asks everything
            # Conflicts: one question at a time; the last answer starts the run (no extra
            # Confirm). No conflicts: Start / Cancel on the mandate itself.
            if m.conflicts:
                await self.say(ctx, mandate_text(m))
                await self.say(ctx, conflict_text(m, 0), conflict_buttons(m, 0))
            else:
                await self.say(
                    ctx, mandate_text(m), [[("✅ Start", "m:ok"), ("✖️ Cancel", "m:no")]]
                )
        elif kind is Question.CONFIRM_CALLS:
            await self.say(ctx, "Start the calls?", [[("▶️ Go", "k:go"), ("⏹ Stop", "k:stop")]])
        elif kind is Question.APPROVE:
            rec = Recommendation.model_validate(q["recommendation"])
            state = self.run.graph.get_state(self.run.config).values if self.run else {}
            names = (
                {c.id: c.name for c in state["shortlist"].candidates}
                if "shortlist" in state
                else {}
            )
            await self.say(ctx, recommendation_text(rec, names))
            buttons = [
                [
                    (
                        (
                            "✅ Approve ★"
                            if i == rec.recommended_plan_index
                            else f"Approve plan {i + 1}"
                        ),
                        f"a:{i}",
                    )
                ]
                for i in range(len(rec.plans))
            ]
            buttons.append([("✖️ Reject", "a:no")])
            await self.say(
                ctx, "Approve a plan to draft the PO (nothing is sent to suppliers).", buttons
            )

    async def finish(self, ctx: ContextTypes.DEFAULT_TYPE, state: dict[str, Any]) -> None:
        pos = state.get("purchase_orders", [])
        approval = state.get("approval")
        if pos:
            await self.say(ctx, f"✅ Approved. {len(pos)} draft PO(s), <b>not sent</b>:")
            for po in pos:
                doc = InputFile(po.markdown.encode(), filename=f"DRAFT_PO_{po.candidate_id}.md")
                await ctx.bot.send_document(self.chat_id, doc)
        elif approval is not None and not approval.approved:
            await self.say(ctx, "✖️ Rejected. No PO drafted.")
        self.run = None

    # Handlers ------------------------------------------------------------------------------

    def mine(self, update: Update) -> bool:
        chat = update.effective_chat
        ok = chat is not None and chat.id == self.chat_id
        if not ok:
            log.warning(
                "Ignored update from chat %s (TELEGRAM_BUYER_CHAT_ID is %s)",
                chat.id if chat else None,
                self.chat_id,
            )
        return ok

    async def on_text(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if not self.mine(update) or update.message is None or not update.message.text:
            return
        text = update.message.text.strip()
        log.info("Message: %r", text[:80])
        run = self.run
        if run and run.busy:
            await self.say(ctx, "⏳ Still working on the current run.")
            return
        if run and run.question and run.question["question"] == Question.CONFIRM_MANDATE:
            await self.say(ctx, "✏️ Re-reading the request with your correction…")
            await self.drive(ctx, Command(resume={"confirmed": False, "correction": text}))
            return
        run_dir, self.fresh_dir = self.fresh_dir or self.new_run_dir(), None
        self.run = Run(
            graph=build_graph(self.app_config, checkpointer=make_checkpointer()),
            config={"configurable": {"thread_id": str(uuid.uuid4())}},
            run_dir=run_dir,
        )
        await self.say(ctx, "🧠 Reading your request…")
        await self.drive(ctx, {"request_text": text, "needs_reading": True, "run_dir": run_dir})

    async def on_button(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        if query is None or not self.mine(update):
            return
        await query.answer()
        run = self.run
        if run is None or run.busy or run.question is None:
            return
        kind, *args = (query.data or "").split(":")
        q = run.question
        if kind == "c":
            m = Mandate.model_validate(q["mandate"])
            i, j = int(args[0]), int(args[1])
            run.choices[i] = m.conflicts[i].resolutions[j].label
            await query.edit_message_reply_markup(None)
            await self.say(ctx, f"👍 {esc(run.choices[i])}")
            if i + 1 < len(m.conflicts):
                await self.say(ctx, conflict_text(m, i + 1), conflict_buttons(m, i + 1))
                return
            choices = [run.choices[k] for k in range(len(m.conflicts))]
            await self.say(ctx, "🔎 Starting the search…")
            await self.drive(ctx, Command(resume={"confirmed": True, "conflict_choices": choices}))
        elif kind == "m":
            await query.edit_message_reply_markup(None)
            if args[0] == "ok":
                await self.say(ctx, "🔎 Starting the search…")
            await self.drive(
                ctx, Command(resume={"confirmed": args[0] == "ok", "conflict_choices": []})
            )
        elif kind == "k":
            await query.edit_message_reply_markup(None)
            await self.drive(ctx, Command(resume={"go": args[0] == "go"}))
        elif kind == "a":
            await query.edit_message_reply_markup(None)
            who = update.effective_user.full_name if update.effective_user else "telegram"
            answer: dict[str, Any] = (
                {"approved": False, "approved_by": who}
                if args[0] == "no"
                else {"approved": True, "plan_index": int(args[0]), "approved_by": who}
            )
            await self.drive(ctx, Command(resume=answer))

    async def on_stop(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if not self.mine(update):
            return
        if self.run and self.run.busy:
            await self.say(
                ctx, "⏹ Will stop: the current step finishes, then nothing more is asked."
            )
        self.stop_run("stopped by the buyer (/stop)")
        await self.say(ctx, "⏹ Run stopped. Send a new request any time.")

    async def on_start(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if self.mine(update):
            self.stop_run("replaced by a new session (/start)")
            self.open_fresh_dir()
            await self.say(
                ctx,
                "Send me a purchase request in plain words, e.g. “500 Pt100 sensors, "
                "delivery within two weeks, max €22,500 incl. shipping”.",
            )


async def on_error(update: object, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    log.error("Handler failed", exc_info=ctx.error)


def main() -> None:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level="INFO")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per poll otherwise
    load_dotenv()
    setup_logfire()
    bot = Bot(int(os.environ["TELEGRAM_BUYER_CHAT_ID"]))
    app = (
        Application.builder()
        .token(os.environ["TELEGRAM_BOT_TOKEN"])
        .concurrent_updates(True)  # /stop and "still working" answer during a long step
        .build()
    )
    app.add_handler(CommandHandler("start", bot.on_start))
    app.add_handler(CommandHandler("stop", bot.on_stop))
    app.add_handler(CallbackQueryHandler(bot.on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, bot.on_text))
    app.add_error_handler(on_error)
    print("Bot running (long polling). Ctrl+C to stop.")
    app.run_polling()


if __name__ == "__main__":
    main()
