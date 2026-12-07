# Setup: replay the demo from zero

This guide takes you from a fresh laptop to the full demo: a purchase request sent in Telegram, a live voice negotiation you can hear, the dashboard in the browser, and an approved draft purchase order.

You don't have to do everything. Pick a level and stop there:

| Level | You get | You need | Time |
|---|---|---|---|
| **1. Offline replay** | The whole pipeline in the terminal, plus the dashboard | Nothing (no accounts, no keys) | 5 min |
| **2. Telegram demo** | The buyer's side in Telegram: request → mandate → conflict question → recommendation → approve → draft PO | OpenAI key, Telegram bot | +15 min |
| **3. Live voice call** | The buyer agent negotiating out loud with supplier D | ElevenLabs account (free plan is enough) with 2 agents: Buyer and Supplier D | +15 min |

Each level builds on the one before it.

---

## Level 1: offline replay (no keys)

### 1.1 Install the tools

You need a terminal on Linux or macOS (on Windows, use WSL) and **uv**, which installs Python and every library for you.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh   # installs uv; open a new terminal afterwards
```

For the voice call in level 3 you also need the audio library PortAudio:

```bash
sudo apt install libportaudio2      # Debian / Ubuntu
brew install portaudio              # macOS
```

### 1.2 Get the code

```bash
git clone https://github.com/sergkuzn/hackaton-ai-maikers-2026-12-07.git procurement-agent
cd procurement-agent
uv sync                 # downloads Python 3.12 and all dependencies into .venv/
cp env.example .env     # the file where your keys will go (stays on your laptop, never committed)
uv run pytest           # should end with "160 passed"
```

### 1.3 Switch to replay-only mode

Open `data/config.json` and set it to:

```json
{
  "voice_mode": "text",
  "demo_mode": true,
  "confirm_before_calls": false,
  "live_calls": []
}
```

This means: research results and all supplier calls come from the recordings in `data/cache/`, and nothing calls an outside service.

### 1.4 Run it

Open two terminals in the project folder.

**Terminal 1**, the dashboard. It opens in your browser at http://localhost:8765 and always shows the newest run:

```bash
uv run python -m app.ui --open
```

**Terminal 2**, the pipeline:

```bash
uv run run.py --mandate data/mandate.json --yes        # Run 1: "as cheap as possible"
uv run run.py --mandate data/mandate_run2.json --yes   # Run 2: "urgent, DACH only"
```

`--yes` answers every question for you. Leave it out to type the answers yourself, including which plan to approve.

**What you should see:** the research and call lines say `replayed from data/cache/…` / `replayed`: in this mode nothing is live (see [data/cache/README.md](data/cache/README.md) for what the recordings are). Run 1 recommends Shenzhen TempTech (supplier D) at €17,637.50 landed. Run 2 recommends Messtechnik Vertrieb (supplier B) at €21,600. You'll also see a warning that the explanation LLM failed: without a key, the code writes the explanation text itself. Everything a run produces (event log, call transcripts, recommendation, draft PO) goes to `runs/<date-time>/`.

The full story behind the two runs is in [docs/demo-story.md](docs/demo-story.md).

---

## Level 2: the Telegram demo

### 2.1 OpenAI key

The agent uses an LLM to read the free-text request, write the selection reasons and write the recommendation text.

1. Go to https://platform.openai.com/api-keys and sign in.
2. Click **Create new secret key**, give it a name, and copy the key (it starts with `sk-`).
3. Make sure the account has a little credit (Settings → Billing). A demo run costs a few cents.
4. In `.env`, set:

   ```bash
   OPENAI_API_KEY=sk-...
   ```

The default model is `openai:gpt-5.4-mini` (the `MODEL` line in `.env`). To use Claude instead, set `MODEL=anthropic:claude-sonnet-5-5` and `ANTHROPIC_API_KEY=sk-ant-...`. The live research step only works with OpenAI, but the demo reads research from the cache, so it doesn't need it.

### 2.2 Create the Telegram bot

1. In Telegram, open a chat with **@BotFather** (the official bot with the blue check mark).
2. Send `/newbot`. Give the bot a display name (e.g. *Procurement Agent Demo*) and then a username that ends in `bot` (e.g. `my_procurement_demo_bot`).
3. BotFather replies with a token like `123456789:AAH...`. Put it in `.env`:

   ```bash
   TELEGRAM_BOT_TOKEN=123456789:AAH...
   ```

### 2.3 Find your chat id

The bot answers exactly one person, the buyer. Tell it who you are:

1. In `.env`, set `TELEGRAM_BUYER_CHAT_ID=0` for now.
2. Start the bot: `uv run python -m app.bot`
3. In Telegram, open your new bot and send `/start`.
4. The terminal prints a line like `Ignored update from chat 987654321 (TELEGRAM_BUYER_CHAT_ID is 0)`. That number is your chat id.
5. Stop the bot (Ctrl+C), put the number in `.env`, and start the bot again:

   ```bash
   TELEGRAM_BUYER_CHAT_ID=987654321
   ```

Only one program may run a given bot at a time. If two laptops run the same token, Telegram reports a "Conflict" error. Each person replaying the demo should create their own bot.

### 2.4 Play the demo in Telegram

Keep `data/config.json` as in step 1.3. Open two terminals:

```bash
uv run python -m app.ui --open     # terminal 1: dashboard
uv run python -m app.bot           # terminal 2: bot
```

In Telegram:

1. Send `/start`. This gives the dashboard a clean, empty run.
2. Send the **Run 1** request, copied exactly:

   > Purchase 500 industrial temperature sensors (Pt100, class A, G1/2, 100 mm, 4–20 mA, M12, IP67). We need delivery within two weeks. Target price is €40 per unit, with a maximum budget of €22,500 including shipping. As cheap as possible.

3. The bot shows the mandate it understood (**Must** / **Prefer** / **We assumed**) and asks a conflict question: the cheapest suppliers ship by sea, which takes longer than two weeks. Tap **Allow air freight**.
4. Watch the progress messages in Telegram and the dashboard: research, selection (C is dropped as too expensive), three supplier calls, the plans.
5. The recommendation arrives with buttons. Tap **✅ Approve ★**. The bot sends the draft purchase order as a `.md` file. It is marked as a draft, and nothing is ever sent to a supplier.
6. Send `/start` again, then the **Run 2** request:

   > Need 500 Pt100 sensors (class A, G1/2, 100 mm, 4–20 mA, M12, IP67), urgently, for a critical production line. DACH suppliers only, max €48 per unit, delivery within 10 days.

   This time D (China) and the Polish supplier are excluded, and B wins.

`/stop` cancels a run at any time.

**Why exactly these words?** The cached calls are used when the request has the same region limit and the same deadline as one of the two demo runs. A different request (or tapping **EU only** in Run 1) still works, but the suppliers are then called live in text mode, which needs the OpenAI key and takes a few minutes.

---

## Level 3: the live voice call

In the demo, the buyer agent calls supplier D live, and you hear both voices through the speakers. The other calls are replayed from the cache. This needs ElevenLabs agents: one **buyer** and one per supplier you want to call by voice.

**For the demo you need only two agents: Buyer and Supplier D.** Agent IDs are read only when a call is actually made by voice. A and B are replayed from the cache, and Run 2 is replayed entirely, so their agents are never used. Even if a call to a supplier without an agent does happen (a request that doesn't match a demo run), it falls back to text mode instead of failing. Create A, B and C only if you want every call to be a voice call.

The app sends each agent its system prompt and first message from the files in `prompts/` at the start of every call. So the dashboard needs only the settings below, and you can leave the prompt text in the dashboard short.

### 3.1 ElevenLabs account and API key

1. Sign up at https://elevenlabs.io and open the **Agents** platform. The **free plan** is enough: it comes with a monthly allowance of credits, which covers a few test calls plus the demo call. A call runs two agents at once (buyer and supplier), so it uses credits about twice as fast as a single conversation; keep `Max conversation duration` at 300 s (step 3.2) and check the remaining credits in your profile before the demo.
2. Open your profile menu → **API Keys** → **Create API key**.
3. Give it at least the **ElevenAgents: Write** permission. With only that permission, the call still works, but fetching the call record afterwards may fail with a 401/403 warning. If you want those records (they hold the agents' reasoning summaries), also allow reading conversation history.
4. Put the key in `.env`:

   ```bash
   ELEVENLABS_API_KEY=sk_...
   ```

### 3.2 Create the agents

**Quick way: one command.** Our agents' settings are saved in [data/elevenlabs/](data/elevenlabs/): LLM, voice, the 16 kHz audio formats, call limit, authentication, prompt overrides, reasoning summaries, and the buyer's `End call` and `check_offer` tools. Create the agents from those files:

```bash
uv run python -m app.calls.agents create          # Buyer + Supplier D (enough for the demo)
uv run python -m app.calls.agents create --all    # all five agents
```

The command creates the agents on the account of your `ELEVENLABS_API_KEY` and prints the `ELEVENLABS_AGENT_*=agent_...` lines. Paste them into `.env` and go on with step 3.3. If your account can't use one of our voices, the agent is created with the default voice instead, and the command tells you so. Pick another voice on that agent's **Voice** tab if you like.

**Manual way.** If the command fails, or you want to see what it sets, create the agents by hand. Create a **blank agent** for each row:

| Agent name | `.env` variable | Suggested LLM | Voice |
|---|---|---|---|
| Buyer | `ELEVENLABS_AGENT_BUYER` | a strong model (we use Claude Sonnet 5.5) | any calm, professional voice |
| Supplier D | `ELEVENLABS_AGENT_SUPPLIER_D` | a fast model (we use GPT-5.4 mini) | a different voice from the buyer |
| Supplier A, B, C (optional) | `ELEVENLABS_AGENT_SUPPLIER_A` … `_C` | a fast model | one distinct voice each |

On **every** agent, set:

1. **Agent** tab
   - **Language:** English.
   - **First message:** leave it empty.
   - **System prompt:** any short text, e.g. `The app loads this prompt at call start.`
   - **LLM:** as in the table.
2. **Voice** tab: pick a voice. Giving every agent a different voice makes the call easy to follow.
3. **Advanced** tab
   - **TTS output format:** `PCM 16000 Hz`.
   - **User input audio format:** `PCM 16000 Hz`.

     Both matter: the bridge between the two agents works only at 16 kHz.
   - **Max conversation duration:** 300 seconds.
4. **Security** tab
   - Turn on **Enable authentication**.
   - Under **Overrides**, allow **System prompt** and **First message**. Without this the agents ignore our prompt files.
5. Optional: turn on **reasoning summaries** for the buyer. The dashboard then shows why it said what it said.
6. Copy the **agent ID** (shown under the agent's name, starts with `agent_`) into `.env`.

On the **Buyer** agent only, add two tools (**Agent** tab → **Tools**):

1. The system tool **End call**, so the buyer can hang up after saying goodbye.
2. A **Client** tool named exactly `check_offer`. This is our code that checks every offer against the buyer's limits during the call.
   - **Description:** `Call this every time the supplier states or changes an offer, before you respond to it. Returns accept, counter (with what to ask for next) or escalate (end the call politely and say you must check with your buyer).`
   - Turn on **Wait for response**.
   - Set the **response timeout** to a few seconds.
   - Add these parameters:

   | Name | Type | Required | Description |
   |---|---|---|---|
   | `unit_price` | number | yes | Offered net price per unit in EUR |
   | `qty` | integer | yes | Quantity this price applies to |
   | `lead_time_days` | integer | yes | Days until delivery at our site |
   | `shipping_cost` | number | no | Shipping cost for the order in EUR, 0 if free |
   | `payment_terms` | string | no | e.g. "net 30", "2% 10 days net 30" |
   | `prepayment_required` | boolean | no | True if the supplier wants payment before delivery |
   | `commitment_required` | boolean | no | True only if the price depends on a framework contract or an annual volume beyond this order |

### 3.3 Test one call on its own

Turn your speakers on, then run:

```bash
uv run python -m app.calls.voice --supplier d
```

The buyer should open with "I am an AI assistant calling on behalf of …", ask for permission to record, and then negotiate. The call takes about 2–3 minutes and is saved to `runs/<date-time>/` as `call.wav`, `transcript.json` and `events.jsonl`. If you hear nothing, the call still runs and `call.wav` is still written. Check the PortAudio install from step 1.1.

If the log warns that an audio format "is pcm_…, set it to pcm_16000", fix the Advanced tab of that agent.

### 3.4 Switch the demo to voice

Set `data/config.json` back to the demo setting:

```json
{
  "voice_mode": "voice",
  "demo_mode": true,
  "confirm_before_calls": false,
  "live_calls": ["supplier_d"]
}
```

Now replay level 2's Telegram flow. In Run 1, supplier D is called live by voice and you hear it. A and B are replayed. Run 2 is replayed entirely. If a voice call fails for any reason, the same negotiation runs in text mode automatically.

---

## All keys at a glance

Everything goes into `.env` in the project folder. [env.example](env.example) is the template.

| Variable | Needed for | Where to get it |
|---|---|---|
| `OPENAI_API_KEY` | Level 2+: reading requests, writing reasons and texts, text-mode calls | platform.openai.com → API keys |
| `MODEL` | Optional: which LLM the pipeline uses (default `openai:gpt-5.4-mini`) | — |
| `ANTHROPIC_API_KEY` | Only if `MODEL` starts with `anthropic:` | console.anthropic.com → API keys |
| `TELEGRAM_BOT_TOKEN` | Level 2+ | @BotFather → `/newbot` |
| `TELEGRAM_BUYER_CHAT_ID` | Level 2+: the only chat the bot obeys | Step 2.3 |
| `ELEVENLABS_API_KEY` | Level 3 | elevenlabs.io → profile → API Keys |
| `ELEVENLABS_AGENT_BUYER` | Level 3 | ID of the Buyer agent |
| `ELEVENLABS_AGENT_SUPPLIER_D` | Level 3 (the demo's live call) | ID of the Supplier D agent |
| `ELEVENLABS_AGENT_SUPPLIER_A` / `_B` / `_C` | Optional: voice calls to A, B, C | IDs of those agents |
| `LOGFIRE_TOKEN` | Optional: tracing of every LLM step | logfire.pydantic.dev, or run `uv run logfire auth && uv run logfire init` instead |
| `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` | Optional: LangGraph tracing | smith.langchain.com |

## Switches in `data/config.json`

| Switch | Meaning |
|---|---|
| `voice_mode` | `"voice"`: calls go through the ElevenLabs agents. `"text"`: the same negotiation as typed messages between two LLMs. |
| `demo_mode` | `true`: research and calls that exist in `data/cache/` are replayed instead of run live. |
| `live_calls` | Personas called live even when a recording exists, e.g. `["supplier_d"]`. |
| `confirm_before_calls` | `true`: the bot asks **Go / Stop** before calling suppliers. |

## When something goes wrong

| Symptom | Fix |
|---|---|
| The bot doesn't react | Check `TELEGRAM_BUYER_CHAT_ID` (step 2.3) and look in the bot's terminal for "Ignored update". |
| `Conflict: terminated by other getUpdates request` | The same bot token runs somewhere else. Stop the other copy. |
| "Missing credentials" / "reasoning LLM failed" | `OPENAI_API_KEY` is missing or has no credit. Offline replay still works. |
| The calls take minutes instead of seconds | The request didn't match a demo run, so the calls run live. Use the exact texts from step 2.4. |
| The voice call falls back to text | Read the warning in the run's `events.jsonl` or on the dashboard. Usually it's a missing agent ID, overrides not allowed (step 3.2, Security tab) or the wrong audio format. |
| No sound | Install PortAudio (step 1.1). `call.wav` in the run folder still has the call. |
| The dashboard is empty | It shows the newest folder in `runs/`. Send `/start` in Telegram or start a run in the terminal. |
