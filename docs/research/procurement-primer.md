# Procurement and Supply-Chain Risk, Explained Simply

*A plain-language version of the hackathon primer (December 2026, Germany/EU focus)*

Numbers in square brackets like [1] point to the source list at the end.

---

## The big idea in three sentences

Buying for a company is not "find the cheapest price". It is a process with rules: someone describes what they need, the buyer collects comparable offers, judges them on **total cost, delivery reliability and risk**, negotiates within limits set in advance, and then **a person with signing power** places the order.

Experienced buyers will like your prototype if it does three things well:

1. **Stays inside the limits.** It respects the price limits and approval rules it was given.
2. **Separates facts from guesses.** A datasheet, a written quote or a stock number checked today is a fact. Everything else is an assumption, and should be labelled as one.
3. **Takes time seriously.** How long delivery takes, how long stock lasts and how long it takes to approve a new supplier matter more than the unit price.

---

## Quick summary

**Challenge 1 (sensor-buying agent)**
- €40–45 per sensor for 500 units is **realistic only for a simple sensor**: a basic Pt100/Pt1000 screw-in probe, maybe with a simple built-in 4–20 mA output, from a smaller German or Austrian maker.
- Branded "smart" sensors (ifm, JUMO, Endress+Hauser) cost about **€110–250** each. They don't fit the budget.
- **Hidden trap:** 500 × €45 = €22,500. That is the whole budget *including shipping*. So if the price reaches the maximum, shipping must be free.
- Since **2 August 2026**, an AI voice agent must say it is an AI (EU AI Act, Article 50) [1].
- It must ask before recording the call (German criminal law, §201 StGB).
- It should **never place a binding order on the phone**.

**Challenge 2 (supply-chain risk)**
- Only a few companies make the plastic used for pipes in Europe. For PE100 in Germany the main names are **LyondellBasell, Borealis, INEOS and SABIC** [2][3].
- For PVC, seven companies make about **85%** of Europe's PVC (industry association ECVM, 2026).
- Two good real-world examples to model your demo on:
  - **2021 Texas freeze:** about 73–85% of US polyethylene/polypropylene production went offline for a while.
  - **2026 Strait of Hormuz crisis:** European polyethylene got about **€1,000–1,200 per tonne more expensive** between February and April.
- **Switching plastic grade is slow.** Even a similar grade needs new testing, and a grade that isn't approved yet can take months [4].

**Data you can really use tomorrow**
- **Free and easy:** GDELT (news), GDACS (disasters), Open-Meteo (weather), FRED (US resin price index), Eurostat/Comext (EU import prices), Destatis (German producer prices), GLEIF (company IDs), Mouser API (sensor prices and stock) [5]–[12].
- **Limited or paid:** Octopart/Nexar (only 100 free parts), NewsAPI (100 requests/day, news delayed 24 hours, development only), North Data, OpenCorporates, ICIS, Platts [13][14].
- **No API and no scraping allowed:** wlw, Europages, Kompass.

---

## 1. How company buying works

### 1.1 The steps, from need to payment

| Step | German word | What happens | Routine or needs thinking? |
|---|---|---|---|
| Need | Bedarf | Someone in production or maintenance needs something | Routine if the system plans it; thinking if it's a new part |
| Purchase request | Bedarfsanforderung (BANF) | Internal form: what, how many, by when, which budget. A manager approves it | Routine |
| Find suppliers | Lieferantenauswahl | First check existing contracts and preferred suppliers, then search the market | **Needs thinking** |
| Ask for offers | Anfrage | RFI = "Can you do this?" RFQ = "What's your price for exactly this?" RFP = "Propose a solution" | Partly routine; writing the spec needs thinking |
| Compare offers | Angebotsvergleich | Make offers comparable, then score them | **Needs thinking** (this is where tools often fail) |
| Negotiate | Verhandlung | Push on price, payment, delivery, volume | **Needs thinking** |
| Purchase order (PO) | Bestellung | The official order, usually created in SAP or similar | Routine, but only someone authorised can sign |
| Order confirmation | Auftragsbestätigung (AB) | Supplier confirms. Buyer checks it matches | Routine; differences need thinking |
| Goods arrive | Wareneingang | Count and check quality | Routine |
| Invoice check | Rechnungsprüfung | Order, delivery and invoice must match ("3-way match") | Routine, mostly automated |

**What this means for you:** the "thinking" steps are understanding the spec, picking suppliers, making offers comparable and negotiating. That is exactly what Challenge 1 is about. **The final order must stay with a human.**

### 1.2 Kinds of buying

- **Direct buying:** things that go *into* your product, like plastic or components. Planned and contract-based.
- **Indirect buying:** things that keep the company running, like IT or office supplies.
- **MRO** (maintenance, repair, operations): spare parts, tools and consumables. Often bought from catalogues or distributors.

**Where do 500 temperature sensors fit?**
- If they go into machines the company sells, they are **direct**.
- If they are for the company's own factory, they are **MRO/indirect**.
- Either way, 500 configurable sensors is too big for "just order online" and too small for a big formal tender. The normal approach: **ask 3–5 suppliers for quotes.** If the need repeats, a long-term contract often follows.

### 1.3 What goes into a request and an offer

**Request for quotation (RFQ):**
- An exact description of the part. For a sensor: sensor type, accuracy class, temperature range, length, diameter, how it screws in, output signal, waterproof rating, certificates.
- Quantity, sometimes with several levels (e.g. 250 / 500 / 1,000).
- Delivery date, delivery address and who pays shipping.
- Documents needed: material certificates, calibration certificate, declaration of conformity.
- Deadline for the offer, how long the offer must stay valid, the buyer's standard terms, a contact person.

**Supplier offer:**
- Price per unit at each quantity level, and the **minimum order quantity (MOQ)**.
- **Lead time**: "from order" or "from stock". These are very different.
- **Incoterm**: who pays and bears risk for transport. Common ones:
  - EXW: buyer picks up at the supplier.
  - FCA: supplier hands goods to the buyer's carrier.
  - DAP: supplier delivers to the buyer's site.
  - DDP: supplier delivers and also pays import duties.
- Shipping and packaging costs.
- **Payment terms**, for example:
  - "30 days net" means pay within 30 days, full price.
  - "2/10 net 30" means pay within 10 days and get 2% off; otherwise pay the full price within 30 days. The 2% discount is called **Skonto** in German.
- How long the offer is valid (usually 30–90 days).
- Warranty (usually 12–24 months between businesses).
- Certificates, country of origin, customs code.
- The supplier's own terms of sale. These usually conflict with the buyer's terms.

**Comparison trap:** "€42, pick up yourself, pay in 30 days, 4 weeks" and "€44, delivered, 2% off if paid in 10 days, in stock" can't be compared until you turn shipping, discount and delivery risk into one number.

**Why buyers love Skonto:** 2% for paying 20 days early works out to roughly **37% interest per year**. Any company with cash takes it.

### 1.4 How buyers compare offers

**Total cost, not unit price.** Landed cost per unit is:
- unit price
- plus shipping and packaging, divided by quantity
- plus customs duties
- minus the Skonto discount, if taken
- plus the cost of quality checks and admin
- plus the expected cost of late delivery (chance of being late × cost of being late)

**Two-step process:**
1. **Throw out** anything that fails a must-have: wrong spec, missing certificates, can't meet the date, or the supplier is on a sanctions list.
2. **Score** the rest with weights.

Suggested weights for this one-off order. These are our estimate, not an official standard:

| What | Weight | How to score 0–10 |
|---|---|---|
| Total landed cost per unit | 35% | Cheapest = 10, at the maximum price = 0 |
| Delivery certainty | 25% | In stock and confirmed = 10; "about 3 weeks" = 4 |
| Technical fit and documents | 15% | Exact match with certificate = 10 |
| Supplier reliability | 15% | Manufacturer or authorised dealer = high; unknown reseller = low |
| Commercial terms | 10% | 30 days, Skonto, 24-month warranty = 10 |

For suppliers they use again and again, companies keep **scorecards**: on-time and complete deliveries, quality problems, price trend, how fast they respond, sustainability and compliance.

### 1.5 Negotiation in practice

**Three ideas to know**
- **BATNA**: your best option if this deal fails. Example: supplier B already offered €44 in writing.
- **ZOPA**: the range where both sides can agree. It lies between your maximum (€45) and the supplier's lowest acceptable price. You don't know their lowest price, so you estimate it.
- **Anchoring**: open low (e.g. "we're at €38") so the final price ends up near your target (€40).

**What buyers actually push on**
- Volume: a bigger order, or a yearly contract for 2,000 pieces delivered in batches.
- Payment: pay faster for a discount, or pay later to keep cash longer.
- Free shipping, or delivery to the site instead of pick-up.
- Delivery: accept a split delivery or a later date in exchange for a lower price.
- Dropping extras, such as individual calibration certificates.
- "We could become a long-term customer."

**Realistic discounts (our estimate, not published data)**
- Catalogue items from a distributor at 500 pieces: usually the volume price is all you get. Maybe 0–5% more, free shipping or a better Skonto.
- Configured sensors from a manufacturer at 500 pieces: about 5–15% below the single-unit price, plus free shipping.
- When you're in a hurry, expect less. **Urgency is the buyer's weakest position.**

**Example phone call (German, the way the voice agent should run it)**

> **Agent:** "Guten Tag, hier ist der KI-Einkaufsassistent der Firma Muster GmbH – ich bin ein KI-System und rufe im Auftrag unseres Einkaufs an. Darf ich das Gespräch zu Dokumentationszwecken aufzeichnen?"
> *(Hello, this is the AI purchasing assistant of Muster GmbH. I'm an AI system calling for our purchasing team. May I record this call for our records?)*
>
> **Supplier:** "Ja, okay. Worum geht's?" *(Yes, okay. What's it about?)*
>
> **Agent:** "Wir haben Bedarf an 500 Pt100-Einschraubfühlern, Klasse A, G½, 100 mm Einbaulänge, mit 4–20-mA-Kopftransmitter, IP67, Lieferung innerhalb von zwei Wochen nach Bestellung frei Haus nach Stuttgart. Können Sie das liefern, und zu welchem Preis?"
> *(We need 500 Pt100 screw-in sensors, class A, G½ thread, 100 mm long, with 4–20 mA output, IP67, delivered free to Stuttgart within two weeks of ordering. Can you do that, and at what price?)*
>
> **Supplier:** "Listenpreis liegt bei 51 Euro, bei 500 Stück kann ich Ihnen 46,50 machen. Lieferzeit drei Wochen."
> *(List price is €51; for 500 I can do €46.50. Delivery in three weeks.)*
>
> **Agent:** "Danke. Wir liegen mit einem anderen Angebot deutlich darunter, und zwei Wochen sind für uns zwingend. Wäre eine Teillieferung möglich – 300 Stück ab Lager, Rest in drei Wochen?"
> *(Thanks. We have another offer well below that, and two weeks is a must for us. Could you split it: 300 from stock now, the rest in three weeks?)*
>
> **Supplier:** "300 hätte ich da. Preislich kann ich auf 44 gehen, Fracht frei, 30 Tage netto."
> *(I have 300 in stock. I can go down to €44, free shipping, 30 days to pay.)*
>
> **Agent:** "Wenn Sie 2 % Skonto bei Zahlung in 10 Tagen anbieten und uns das schriftlich mit Lieferterminen bestätigen, empfehle ich Ihr Angebot zur Freigabe. Ich selbst kann nicht verbindlich bestellen; die Bestellung kommt schriftlich von unserem Einkauf."
> *(If you add 2% off for payment within 10 days and confirm everything in writing with delivery dates, I'll recommend your offer for approval. I can't place a binding order myself. The order will come in writing from our purchasing team.)*

Note: "we have another offer well below that" must be true. The agent must never invent offers.

**Things suppliers typically say (good for your simulated suppliers)**
- "Das ist schon unser Projektpreis." *That's already our special project price.*
- "Ab 1.000 Stück geht mehr." *From 1,000 pieces we can do better.*
- "Lieferzeit ist unverbindlich / vorbehaltlich Zwischenverkauf." *Delivery time isn't guaranteed / stock may sell in the meantime.*
- "Preise gültig 30 Tage, zzgl. Mindermengenzuschlag." *Prices valid 30 days, plus a small-order surcharge.*
- "Da muss ich Rücksprache mit meinem Vertriebsleiter halten." *I have to check with my sales manager.* This is a real delay, so the agent must schedule a callback.

### 1.6 Legal and ethical rules for an AI that negotiates by phone

*This is not legal advice. Treat these as design rules.*

**1. Say it's an AI (EU AI Act, Article 50)**
- In force since **2 August 2026**. It was not postponed [1].
- Anyone talking to an AI must be told, unless it's obvious. → **Say it at the start of every call.**
- AI-generated audio must also carry a machine-readable marker. The grace period for older systems ended on **2 December 2026** [15][1].

**2. Ask before recording (§201 StGB)**
- Recording a private conversation without consent is a **crime in Germany** (up to 3 years in prison or a fine).
- Ask at the start. If they say no, don't record. Take notes instead and send a written summary by email.
- Live transcription without saving is a grey area. Treat it like recording.

**3. Cold calls (UWG §7)**
- Sales calls to businesses need at least "presumed consent". Courts read this strictly [16][17].
- A buyer calling a supplier **to buy** what the supplier openly sells is much less of a problem. Interest is obvious.
- Keep the call strictly about the purchase.
- Promotional **emails** need explicit consent even between businesses [18]. A request for a quote is not promotion.

**4. Personal data (GDPR)**
- Names and numbers of sales staff are personal data.
- Legal basis: "legitimate interest" (normal business contact before a contract).
- If asked, explain who you are, why you have their data and how long you keep it. Or put it in the follow-up email.
- Store as little as possible and delete recordings when done.
- Voice or AI providers outside the EU need a data-processing contract.

**5. When does a phone call become a contract?**
- In Germany, a contract **doesn't need to be written**. An offer on the phone must be accepted right away. A clear "Yes, we'll take 500 at €44" **can be a binding purchase**.
- What an AI says for a company usually counts as the company speaking. The company can be bound even if the AI went beyond its internal limits.

**6. The confirmation-letter trap ("kaufmännisches Bestätigungsschreiben")**
- Between businesses: if one side sends a written summary of a phone agreement and the other side doesn't object quickly (usually within 1–3 days), **the summary becomes binding**, even with small changes.
- **Design rule:** the agent must say it cannot make contracts. The system must read every incoming confirmation and flag differences so a human can object immediately.

**7. Ethics**
- Never pretend to be human.
- Never invent competing offers.
- Stay within the limits.
- Log everything.

---

## 2. Finding suppliers and checking them

### 2.1 Where buyers look

| Where | Examples | API? | Good for the hackathon? |
|---|---|---|---|
| Electronics/automation distributors | Mouser, Digi-Key, Farnell, RS, TME, Conrad, Bürklin, Reichelt, Automation24 | Mouser, Digi-Key, Farnell, TME: yes, free keys. RS, Conrad: limited | **Best source of real prices, stock and volume prices** |
| Price comparison sites | Octopart (Nexar), Findchips | Nexar: yes, only 100 free parts | Good for a demo; use the free parts carefully |
| Manufacturer websites | WIKA, JUMO, Endress+Hauser, Siemens, ifm, B+B Thermo-Technik, Rössel | Usually no API, some online shops | Reading a few product pages is usually fine; check robots.txt and terms |
| Business directories | wlw, Europages, Kompass, ThomasNet (US) | No free API; scraping forbidden | **Build a small supplier list by hand** |
| Trade fairs and industry associations | SPS Nuremberg, K fair (plastics, next in October 2028), ACHEMA; ZVEI, VDMA, KRV, GKV [19] | No API | Good for building the supplier list by hand |

### 2.2 Can this company really supply the part?

| What to check | How | Can a computer do it? |
|---|---|---|
| Makes the right product | Read the datasheet PDF and compare it with the spec | Yes (AI extraction + rules) |
| Maker, authorised dealer or reseller? | Manufacturer "where to buy" pages; Octopart marks authorised sellers | Partly |
| In stock / delivery time | Distributor API fields for stock and factory lead time | Yes, but **stock is not the same as lead time** |
| Certificates | ISO 9001 (quality), IATF 16949 (automotive), ISO 14001 (environment); product marks: CE, RoHS, REACH, ATEX/IECEx (explosive areas), SIL (safety) | Partly; ISO certificates have no free central database |
| Company exists and is healthy | Handelsregister (official register, free), North Data (paid API), Creditreform (paid credit scores), GLEIF (free) | Existence: yes. Credit score: paid only |
| Sanctions | OpenSanctions | Yes |
| Production capacity | Rarely public. Ask the supplier | No. Mark it as "not verified" |

### 2.3 Prices: where you can see them

- **Public:** distributor catalogues with volume prices. Example: B+B lists a Pt100 screw-in sensor at €25.78 for 1 piece, dropping to €20.05 at 25 pieces (net) [20].
- **Not public:** custom parts at volume, contract prices, raw materials like plastic. Plastic prices come from paid services such as ICIS, Platts and PIE.
- **How buyers judge a price:**
  - their own previous orders (the best benchmark)
  - competing quotes (usually at least 3)
  - catalogue price minus a typical discount
  - cost models for custom parts
  - prices tied to an index for raw materials

### 2.4 Example: industrial temperature sensors

**What the spec covers**
- **Sensor type:** Pt100/Pt1000 (platinum resistance) or thermocouple (types K, J, N).
- **Accuracy class (standard IEC 60751)** [21][22]:
  - Class AA: ±(0.10 + 0.0017 × |t|) °C
  - Class A: ±(0.15 + 0.002 × |t|) °C
  - Class B: ±(0.30 + 0.005 × |t|) °C
  - Class C: ±(0.60 + 0.01 × |t|) °C
  - At 100 °C, class A allows ±0.35 °C and class B ±0.8 °C [23].
  - Each class only applies within a certain temperature range [24][21].
- **Physical build:** temperature range; 2-, 3- or 4-wire; length and diameter (6 or 8 mm are common); thread (G½, G¼, M12); protective tube or not.
- **Electrical and environment:** output (plain sensor, 4–20 mA, IO-Link, HART); connector (M12, DIN plug, terminal head); waterproof rating (IP65/67/69K); explosion protection (ATEX); material (stainless steel).

**Main suppliers in Germany, Austria and Switzerland**
- **Premium:** Endress+Hauser, WIKA, JUMO, Siemens.
- **Factory automation:** ifm.
- **Smaller specialists:** B+B Thermo-Technik, Rössel, Guenther, Electronic Sensor, BMG Baumgart, many regional sensor makers.
- **Distributors:** Automation24, Reichelt, Conrad, Bürklin, RS, Mouser, Digi-Key.

**Real prices seen online (December 2026, before VAT unless noted)**

| Sensor | Example | Price | Delivery |
|---|---|---|---|
| Plain Pt100 screw-in, cable | B+B, G½, PVC cable | €19.90 → €16.75 at 25 pcs | In stock [20] |
| Pt100 with built-in 4–20 mA, M12 plug | B+B (−20…+125 °C) | €45.31 at 5 pcs → **€42.92 at 10 pcs** | Shop item [20] |
| JUMO Pt100, class AA, M12 | Reichelt | €112.79 with VAT (≈ €95 net) | In stock [25] |
| Pt100 with 4–20 mA, DIN plug | BMG Baumgart TR 100 | €172.70 | 20 days [26][27] |
| ifm TA2502 (4–20 mA/IO-Link) | Various dealers | about €190–250 | Often in stock, sometimes not [28]–[31] |

**Verdict**
- €40–45 at 500 pieces is **realistic** for a standard Pt100/Pt1000 screw-in sensor, possibly with a simple 4–20 mA output, from a smaller German/Austrian maker.
- It is **not realistic** for branded smart sensors, explosion-proof sensors, or sensors with protective tubes and terminal heads. Those cost 2–5 times more.
- **Two-week delivery** is possible from stock or for standard models. Custom versions usually take 2–4 weeks.

---

## 3. How multi-level supply chains work

### 3.1 The tiers, using plastic pipes as the example

Seen from the pipe maker:

| Tier | Who | Examples | Note |
|---|---|---|---|
| Tier-3 | Raw inputs: oil/naphtha, ethane gas, salt/chlorine (for PVC) | Refineries, gas importers, chlorine plants | Middle East and US supply matters here |
| Tier-2 | "Crackers" that turn oil/gas into ethylene and propylene; for PVC, ethylene + chlorine → VCM | Dow Böhlen, TotalEnergies Antwerp, INEOS Cologne, BASF Ludwigshafen | Often owned by the same group as Tier-1 |
| Tier-1 | Plastic producers selling pellets | LyondellBasell (Hostalen CRP 100, Wesseling), Borealis (BorSafe, Sweden/Finland), INEOS (Eltex TUB, France/Belgium), SABIC (Vestolen A, Germany) | **PE100 for pressure pipes usually arrives ready-coloured from the producer**, so there's usually no separate compounder |
| You | Pipe maker | PE/PVC/PP pipe factory | PVC pipe makers mix their own recipe (PVC + stabiliser + chalk + white pigment + lubricant), which adds additive suppliers |
| Customers | Wholesaler → builder or utility | Building-material wholesalers, water and gas companies | Utilities often require plastic from an approved list |

### 3.2 Who makes the plastic, and how few of them there are

**PE100**
- The PE100+ Association's quality list is the reference many utilities require [2].
- The main European entries:
  - LyondellBasell: Hostalen CRP 100, made in Germany [2]
  - Borealis: BorSafe, made in Sweden/Finland [2]
  - INEOS: Eltex TUB, made in France/Belgium [2]
  - SABIC: Vestolen A, made in Germany [3]
  - Plus ORLEN Unipetrol, Borouge and some Asian producers [32]
- In practice a German pipe maker has only **3–5 realistic approved sources**. That is very concentrated.

**Owners keep changing**
- LyondellBasell is moving its European plants to a new company under AEQUITA.
- SABIC agreed in January 2026 to sell its European business to AEQUITA for $500 million. Trade reports say this closed on 1 December 2026.
- → Supplier data gets old quickly. Store "who owns this plant" **with a date**.

**PVC**
- Seven companies make about 85% of Europe's PVC: INEOS Inovyn, Kem One, Shin-Etsu, Orbia Vestolit, Vynova, Westlake Vinnolit and Ercros.
- Vynova is insolvent:
  - Its Wilhelmshaven site went into provisional insolvency in December 2025.
  - Westlake reportedly bought that site in June 2026. One report puts it at about 380,000 t/year.
  - Vynova Belgium has also filed for bankruptcy.

**Plants are closing across Europe**
- About **11 million tonnes per year** of capacity has closed, been paused or been scheduled to close since 2024 (ChemOrbis estimate) [33]. Examples:
  - Dow Böhlen cracker, closing by end of 2027. Sources disagree on its size: 510 or 560 kt/year [34][35].
  - TotalEnergies' smaller Antwerp cracker, by end of 2027 [36].
  - SABIC Wilton (closed 2025) and one Geleen cracker [33][34].
  - Versalis Brindisi and Priolo in Italy [37].
  - Dow Terneuzen, partly paused [38].
- Dow's CEO said 15–20% of European ethylene capacity is coming out.

### 3.3 What happened in past disruptions

| Event | What happened | Effect downstream and how long |
|---|---|---|
| **Texas freeze, Feb 2021** | Power, gas and water cut on the US Gulf Coast. About 70 "force majeure" notices. Roughly 73–85% of US PE/PP production offline | Restart took weeks. Plastic prices up 30–50% in 2021. US PVC pipe material up to 60%. Recovery took about 6 months. In Germany the pipe association KRV warned of sharply restricted supply in March 2021 and said imports couldn't fill the gap. A sewer-pipe plastic index rose about 85% in a year [39]–[43] |
| **2022 energy crisis** | European gas prices 2.8× higher than 2021 [44] | Plastic output fell 9.2%. Plants slowed down rather than stopped suddenly. Higher costs later led to the closures [44] |
| **Closure wave 2023–2027** | Plants shutting for good (see 3.2) | Slow effect: fewer local sources, more imports, longer delivery times, more dependence on the Middle East and US |
| **Strait of Hormuz crisis, from ~March 2026** | Gulf plastic exports disrupted. 34+ force majeure or rationing notices by mid-March. Ethylene price +€450/t in April [45][46] | PE about **€1,000–1,200/t more expensive in April than in February**. Warnings of a European PE shortage "within six weeks" [19][47]. KRV said companies can't absorb costs this big themselves. By September, EU import prices were still +31% for PE (≈ €1.30/kg) and +25% for PVC [7]. US resin price index: 312.7 (Mar) → 376.9 (May) → 335.9 (Oct) [48]–[51] |

**The pattern to build into your demo:** when a plastic producer declares force majeure:
- prices jump **within days**
- there are **2–6 weeks** of rationing
- things return to normal over **3–9 months**

**Price pain lasts longer than the physical shortage.**

### 3.4 Why companies can't see past their direct suppliers

**Why visibility stops at Tier-1**
- Suppliers keep their own sources secret.
- Contracts only connect neighbouring tiers.
- Distributors hide where things come from.
- Parts lists show part numbers, not who makes the materials.
- Information gets old fast, for example when owners change.

**How companies build visibility anyway**
- Questionnaires to suppliers, often required by German supply-chain law.
- Breaking down parts lists and linking each material to its producer and plant. Example: "Hostalen CRP 100 black → made in Germany".
- Customs data. US shipping records via ImportYeti/Panjiva are useless for trade inside the EU. EU data (Comext) only shows totals per country and product.
- Material certificates (type "3.1"), which name the producing plant.
- Paid monitoring companies: Everstream, Resilinc, Interos, Sphera, Prewave. They combine private supplier maps with AI news monitoring.

**What you can copy with free data**
- Link material → producer → plant using public lists (PE100+ list, KRV material list, ECVM members).
- Put plant locations on a map to check weather and disasters.
- Find owners via GLEIF and Wikidata.
- Detect events via GDELT and RSS.
- See which countries the EU imports from via Comext.
- **Label every link** as verified, public, inferred or assumed.

**Laws pushing for visibility**
- The German supply-chain law (LkSG) has applied since 2023 to big companies, but its reporting duty has been weakened.
- The EU version (CSDDD) was cut back in 2025.
- **Check the current status before mentioning details in your pitch.**

### 3.5 The key calculations

These formulas are standard.

| Name | Formula | Plain meaning |
|---|---|---|
| Days of stock left | stock ÷ daily use | How many days you can keep producing |
| Days left during a partial outage | stock ÷ (daily use − supply still arriving per day) | Same, but counting the suppliers still delivering |
| Safety stock | z × √(LT × σ_d² + d² × σ_LT²) | Extra buffer for when demand or delivery times vary. z = how safe you want to be (1.65 ≈ 95%) |
| Reorder point | daily use × lead time + safety stock | When stock falls to this level, order more |
| Cost of a stop | lost output × margin + unused fixed costs + penalties + rush costs | What a production stop costs |

In the safety-stock formula: d = average daily use, σ_d = how much daily use varies, LT = lead time in days, σ_LT = how much lead time varies.

**Worked example (made-up demo numbers)**

The setup:
- The pipe factory runs 24/7 and uses **35 t of PE100 per day**.
- Supplier A (the plant that shuts down) provides 60%, supplier B 30%, supplier C 10%.
- **700 t** in stock.

Safety stock and reorder point:
- Use varies by 6 t/day, lead time is 10 days and varies by 3 days, z = 1.65.
- Safety stock = 1.65 × √(10 × 36 + 35² × 9) ≈ **176 t**.
- Reorder point = 35 × 10 + 176 = **526 t**.

How long the stock lasts:
- With no supply at all: 700 ÷ 35 = **20 days**.
- If B and C keep delivering 40% (14 t/day), you're short 21 t per day. Stock lasts 700 ÷ 21 ≈ **33 days**.
- Warning: that assumes B and C can keep delivering normally. In a market-wide shortage they will ration.

| If supplier A is down for | Missing material | Stock left at the end | What happens |
|---|---|---|---|
| 2 weeks | 294 t | 406 t | No stop, but stock is below the reorder point → reorder and buy on the spot market |
| 4 weeks | 588 t | 112 t | No stop, but **below safety stock**. Any delay from B or C stops the lines |
| 8 weeks | 1,176 t | Runs out around day 33 | About 23 days at 40% output → about **483 t of pipe not made**. At an assumed €600/t margin that is about **€290,000 lost**, plus penalties and rush costs |

**Add a recovery period.** After the outage ends, the supplier needs time to restart and catch up, and transport adds 3–10 days. Model it as "outage + 1–2 weeks".

### 3.6 What companies do about it, and why switching is slow

**Options, fastest first**

1. **Buy more from approved suppliers.** Fastest, if they have spare volume. In a market-wide shortage they **ration** based on how much you bought before.
2. **Spot buying from traders.** Fast but expensive. It must be **the exact same approved grade**, or you're back to the approval problem.
3. **Approve a new plastic grade or supplier.** Slow:
   - Water-pipe standards require **new type testing whenever the plastic changes** [4][52].
   - A similar grade (same strength class) needs a shorter test set. A different class needs full testing, like a new product [4].
   - In Germany, material approval (DIN CERTCO) is done **separately for each material and each production site**. The KRV material list and the DVGW/DINplus pipe certificates depend on it [53].
   - The tests take hundreds to thousands of hours: notch test at 80 °C (≥500 h), pressure tests (>100 h and >2,500 h), plus drinking-water hygiene tests [53].
   - Extra-crack-resistant "PE100-RC" grades must pass four more tests [54].
   - **Our estimate (no official duration exists):**
     - Grade already approved and listed: about **6–10 weeks**.
     - Grade not yet listed in Germany: **6–12+ months**.
4. **Use a different material.** Generally **not allowed** for pressure pipes. Standards (EN 12201, EN 1555, EN 1452, DIN 8074/8075) and utilities fix the material class. Recycled plastic is limited by safety rules and quality requirements [55]. Sewer pipes (EN 13476) have more freedom.

**Demand-side options**
- Serve high-margin and contracted orders first.
- Ration customers.
- Make products that use less plastic.

**Passing costs to customers**
- Contracts with **price adjustment clauses** tied to an index. Examples: the German producer price index for plastics (Destatis 61241) [56][8], or a published plastic price quote.
- Public construction contracts use similar clauses based on Destatis indices [57].
- In 2026, PVC producers reportedly switched from quarterly to monthly prices to pass costs on faster [46].

---

## 4. Free and cheap data sources

| Source | What you get | How to access | Cost / limits | Useful for |
|---|---|---|---|---|
| **GDELT** | Worldwide news events, updated every 15 min | REST, no key | Free | **High**: alerts on "force majeure", plant names |
| **RSS from trade press** | Headlines from Plastics News, KI, Plasteurope, CHEManager, ICIS | RSS | Headlines free; articles and prices paid | High for realism; show headline + link only |
| **NewsAPI** | Keyword news search | REST, key | Free: 100/day, **24 h delay**, development only. Paid: $449/month [58] | Medium (demo only) |
| **GDACS** | Earthquakes, storms, floods, fires, with green/orange/red alerts and map shapes [11] | REST/RSS, no key [59] | Free | **High**: overlay on plant locations |
| **Open-Meteo** | Weather forecast and history back to 1940 | REST, no key [5] | Free non-commercial: 10,000 calls/day [60][6][12] | **High**: freeze/heat/flood risk at plants |
| **DWD / Copernicus** | German weather warnings; EU flood and emergency maps | Files/APIs | Free | Medium (more work) |
| **FRED** | US plastic resin price index [50] | REST, free key | Free | Medium: shows price shocks [51] |
| **World Bank Pink Sheet** | Monthly oil and gas prices (no plastics) | Excel | Free | Medium: raw-material proxy |
| **Eurostat / Comext** | EU producer prices; import values and volumes for PE, PP, PVC by country | REST/bulk | Free | **High**: free plastic price proxy (€/kg) + import map |
| **Destatis GENESIS** | German producer price index for plastics [61][56] | REST, registration | Free | High for price clauses |
| **ICIS / Platts / PIE / KI** | Real plastic market prices | Subscription | Expensive | Best quality, but not available tomorrow |
| **UN Comtrade** | Trade between countries by product | REST, key | Free with daily limit | Medium |
| **GLEIF** | Company IDs, addresses, parent companies | REST, no key | Free | High for ownership links |
| **Wikidata** | Companies, plants, owners, locations (incomplete) | SPARQL | Free | Medium |
| **OpenCorporates** | Company registry data | REST, key | Free only for public-benefit use | Low–medium |
| **North Data** | German/EU company data and finances | Web (limited free), paid API | Paid | Medium (manual checks) |
| **Handelsregister** | Official German company register | Web only; no automated access allowed | Free | Manual checks only |
| **OpenSanctions** | Sanctions lists | REST/bulk | Free non-commercial | High for compliance check |
| **ImportYeti / Panjiva** | US shipping records | Web / paid | Free / paid | Low for EU |
| **Mouser API** | Products, stock, volume prices, lead times | REST, key | Free; 30 calls/min, 1,000/day [10] | **High** for Challenge 1 |
| **Digi-Key API** | Product search, prices, stock | OAuth2 | Free with daily limits | High |
| **Farnell, TME APIs** | Product, price, stock | REST, key | Free with limits | High (strong in EU) |
| **Nexar (Octopart)** | Offers from many distributors, authorised flag | GraphQL | Free: only **100 parts** [62] | High value, tiny budget: save results |

**Tip:** download and save everything into JSON files **tonight**. Rate limits and delays (like NewsAPI's 24 hours) will otherwise break a live demo.

---

## 5. What a convincing prototype looks like

### 5.1 How experts will judge it

**Challenge 1: what impresses**
- A clear **mandate** the agent visibly follows: target price, maximum price, delivery time, budget with shipping, allowed delivery terms, payment preferences, when to walk away.
- Offers compared on **landed cost after discount**, delivery certainty and spec differences.
- AI disclosure, recording consent and a "I can't place the order" script built in. A follow-up email asking for the written quote. A human approval step with a log.
- Spotting the budget trap: 500 × €45 = €22,500 leaves no room for shipping.

**Challenge 1: what looks naive**
- Ranking only by unit price.
- Believing a reseller's "2 weeks" without checking.
- Assuming a distributor's stock is reserved for you.
- Inventing competing offers.
- Letting the bot say "yes, we'll order".
- Calling 50 random companies from a scraped list.

**Challenge 2: what impresses**
- Every link in the graph shows **evidence and confidence**. Example: "made in Germany, source: PE100+ list" versus "assumed".
- Stock coverage based on real usage and the supply still arriving.
- Scenarios where the remaining suppliers ration, plus the recovery period.
- Alternatives filtered by **approval status**: already approved, or needs re-testing (and how long that takes).
- Emails asking for rationed volume, the exact grade, the 3.1 certificate and delivery dates.

**Challenge 2: what looks naive**
- "Switch to supplier X tomorrow" for pressure-pipe plastic.
- Forgetting that force majeure hits the whole market, so everyone calls B and C at the same time.
- Only looking at shortage, not at price increases.
- Treating negative news sentiment as proof of an outage.

### 5.2 Common mistakes in these AI tools

- Looking only at unit price, not total cost and risk.
- Mixing up **distributor stock** (available now, not reserved) and **manufacturer lead time** (weeks, not guaranteed).
- Mixing prices with and without VAT (business prices are without the 19% VAT), or mixing delivery terms.
- Presenting guesses, AI inferences or old data as facts. **Every fact needs a source, a date and a confidence level.**
- Ignoring minimum quantities, pack sizes, offer validity and the supplier's terms.
- No human approval or log; the AI acts beyond its authority.
- Supplier data that never updates, even though owners change and plant closures are announced years ahead.
- Treating "similar" materials as interchangeable despite standards and approvals.

### 5.3 Glossary (English – German)

| English | German | Simple meaning |
|---|---|---|
| Purchase requisition | Bedarfsanforderung (BANF) | Internal request to buy something |
| Purchase order (PO) | Bestellung | The official order |
| Order confirmation | Auftragsbestätigung (AB) | Supplier confirms the order |
| Request for quotation (RFQ) | Angebotsanfrage / Preisanfrage | "Please give us a price" |
| Request for information (RFI) | Informationsanfrage | "Tell us what you can do" |
| Quote / offer | Angebot | The supplier's price proposal |
| Offer comparison | Angebotsvergleich / Preisspiegel | Side-by-side table of offers |
| Framework agreement | Rahmenvertrag | Long-term contract with fixed conditions |
| Call-off order | Abruf | Ordering a batch under that contract |
| Lead time | Lieferzeit / Wiederbeschaffungszeit | Time from order to delivery |
| Delivery date | Liefertermin | When it arrives |
| Minimum order quantity | Mindestbestellmenge | Smallest amount you can order |
| Price break / volume discount | Staffelpreis / Mengenrabatt | Lower price for more pieces |
| Payment terms | Zahlungsbedingungen / Zahlungsziel | When you must pay |
| Early-payment discount | Skonto | Discount for paying early |
| Net 30 | 30 Tage netto | Pay full price within 30 days |
| Offer validity | Bindefrist / Angebotsgültigkeit | How long the price holds |
| Warranty | Gewährleistung / Garantie | Supplier's responsibility for defects |
| Terms and conditions | AGB / Einkaufs- bzw. Verkaufsbedingungen | Standard contract rules |
| Goods receipt | Wareneingang | Delivery arrives |
| Incoming inspection | Wareneingangsprüfung | Checking the delivery |
| Invoice check (3-way match) | Rechnungsprüfung | Order, delivery and invoice must match |
| Supplier | Lieferant | Who you buy from |
| Distributor | Distributor / Händler / Großhändler | Reseller who stocks products |
| Authorised distributor | autorisierter Vertriebspartner | Official dealer of a brand |
| Supplier evaluation | Lieferantenbewertung | Rating a supplier |
| Supplier approval | Lieferantenqualifizierung / -freigabe | Officially allowing a new supplier |
| Total cost of ownership | Gesamtkosten (TCO) | All costs, not just price |
| Bill of materials (BOM) | Stückliste | List of parts/materials in a product |
| Raw material | Rohstoff | Basic input material |
| Inventory | Bestand / Lagerbestand | What's in stock |
| Safety stock | Sicherheitsbestand | Extra buffer stock |
| Reorder point | Meldebestand | Stock level that triggers a new order |
| Days of supply | Reichweite | How long stock lasts |
| Production stop | Produktionsstillstand / Bandstillstand | Factory can't produce |
| Force majeure | höhere Gewalt | "Can't deliver, out of our control" |
| Allocation | Zuteilung / Kontingentierung | Supplier rations limited supply |
| Price escalation clause | Preisgleitklausel | Price moves with an index |
| Spot purchase | Spotkauf | One-off purchase at today's market price |
| Single / dual sourcing | Single / Dual Sourcing | One or two suppliers for a part |
| Power of attorney / authority | Vollmacht | Right to act for the company |
| Commercial letter of confirmation | Kaufmännisches Bestätigungsschreiben | Written summary that becomes binding if not contested |
| Supply-chain due diligence | Sorgfaltspflichten (LkSG) | Legal duty to check suppliers |

---

## Be careful with

- The legal points summarise the law as of December 2026. They are **not legal advice**. Check the LkSG and CSDDD details before stating them.
- Sensor prices are public prices for small quantities. Real quotes for 500 pieces will differ. The discount ranges are estimates.
- Some 2026 crisis numbers come from industry blogs and trackers rather than official sources. Treat those as indicative. Sources disagree on the size of the Dow Böhlen plant.
- How long re-approval takes is our estimate based on test durations. No standard gives a fixed time.
- All numbers in the cheat sheet below are **made up for the demo**.

---

## Cheat sheet (for system prompts and demo data)

### Negotiation mandate

```
mandate = {
  item: "Pt100 screw-in probe, class A (IEC 60751), G1/2, length 100 mm, Ø6 mm, 4–20 mA, M12, IP67, -50…+150 °C",
  qty: 500,
  need_by: "order + 14 days",
  ship_to: "DAP Stuttgart",                 # supplier delivers to our site
  target_unit_net: 40.00,
  max_unit_net: 45.00,
  budget_total_net_incl_freight: 22500,     # if price = 45, shipping must be free
  allowed_incoterms: ["DAP", "DDP", "FCA (if freight ≤ €150)"],
  payment: {preferred: "2% 10 days, net 30", min_acceptable: "net 30", no_prepayment: true},
  must_have: ["CE", "RoHS/REACH declaration", "ISO 9001 supplier"],
  nice_to_have: ["EN 10204 2.2 cert"],
  levers_in_order: ["split delivery", "free freight", "Skonto", "framework 2,000/yr", "price"],
  walk_away: "price > max OR lead time > 14 d for ≥300 pcs OR prepayment",
  authority: "NON-BINDING. Collect written quote. Human approves the order.",
  disclosure: "Say you are an AI first; ask to record; if no, don't record"
}
```

### Offer scoring

- **Weights:** landed cost 35% · delivery certainty 25% · technical fit and documents 15% · supplier reliability 15% · commercial terms 10%.
- **Throw out if:** wrong spec, no CE/RoHS, on a sanctions list, or can't meet the date.

### Sample supplier quotes (made up, but realistic)

| Supplier | Type | Price/unit at 500 | Shipping | Delivery | Payment | Notes |
|---|---|---|---|---|---|---|
| A – Thermo-Sensorik GmbH (Baden-Württemberg) | Manufacturer | €42.90 | Free | 15 working days | 2% 10 days, net 30 | ISO 9001, valid 30 days; 1 week too late |
| B – Messtechnik Vertrieb GmbH (Linz, Austria) | Distributor | €44.00 | Free | 300 now, 200 in 3 weeks | Net 30 | Split delivery; **best fit** |
| C – ifm sensor via authorised dealer | Premium | €178 | Free | 5 days | Net 30 | 4× over budget; only a backup if very urgent |
| D – Czujniki Sp. z o.o. (Poland) | Manufacturer | €36.80 | €240 | 4 weeks | 50% upfront | Cheapest, but too slow and needs prepayment |
| E – Online catalogue (Mouser-style) | Catalogue | €52.10 | Free | 2 days (1,200 in stock) | Net 30 | Over max; backup for a small urgent amount |

**Expected recommendation:** **B**. It is within the limits at €22,000 total, with part of the delivery on time, as long as the dates are confirmed in writing. If the date is critical, an alternative is to buy most from A and an urgent 100 pieces from E.

### Pipe factory demo data (made up)

- **Products:**
  - PE100 water pipe, 110 mm (EN 12201): ≈ 3.0 kg plastic per metre.
  - PVC pipe, 110 mm (EN 1452): ≈ 1.95 kg/m. Recipe: about 95% PVC plus stabiliser, chalk, white pigment and lubricant.
  - PP sewer pipe (EN 13476).
- **Daily use:** PE100 35 t, PVC 20 t, PP 8 t (24/7).
- **Stock:** PE100 700 t (safety stock 180 t), PVC 450 t, PP 160 t.
- **PE100 suppliers:**
  - A: German plant, 60% of supply, 7-day lead time.
  - B: Nordic plant, 30%, 12 days.
  - C: Belgium/France plant, 10%, 10 days.
  - Alternative D: already listed grade, approval about 8 weeks.
  - Alternative E: not listed, approval 6–12 months.
- **Money:** pipe sells for ≈ €2,800/t; margin €600/t; late-delivery penalty 0.5% per week.

### Key formulas

- Days left = stock ÷ (daily use − supply still arriving)
- Safety stock = z × √(LT × σ_d² + d² × σ_LT²)
- Reorder point = daily use × lead time + safety stock
- Shortfall over T days = max(0, (daily use − supply still arriving) × T − stock)
- Lost margin = shortfall × margin per tonne + penalties + rush costs
- Landed cost = price + shipping ÷ quantity + duties − Skonto × price (if taken)
- Skonto as yearly interest = s ÷ (1 − s) × 365 ÷ (net days − discount days)

### Supplier email template (Challenge 2, German)

> **Betreff:** Dringende Anfrage PE100 (Hostalen-CRP-100-äquivalent, schwarz) – Zuteilung Q1
>
> Wir benötigen kurzfristig 400 t PE100-Rohrtyp (gelistet nach KRV-Werkstoffliste / DIN CERTCO), Lieferung frei Werk ab KW 51 in Teilmengen à 25 t. Bitte bestätigen Sie verfügbare Menge, Typbezeichnung, Produktionsstandort, 3.1-Zeugnis, Liefertermine und Preis (inkl. Gültigkeit). Rückmeldung bis [Datum] erbeten.

*In English:* "Urgent request for PE100 (equivalent to Hostalen CRP 100, black), Q1 allocation. We urgently need 400 t of approved PE100 pipe grade, delivered to our plant from week 51 in 25 t batches. Please confirm the quantity you can supply, the grade name, the production site, the 3.1 certificate, delivery dates and price (and how long it's valid). Please reply by [date]."

---

## Sources

1. https://euaiactchecklist.com/eu-ai-act-article-50-transparency.html
2. https://www.pe100plus.com/PE-Pipes/materials/Quality-Material-lists/PE-100-Quality-Materials-List/high-quality-i239.html
3. https://www.pe100plus.com/files/library/PE100_Quality_Materials_09_2013.pdf
4. https://standards.iteh.ai/catalog/standards/cen/0135e5ee-f81e-4a0f-8f35-1c66d6c0d2c1/cen-ts-12201-7-2026
5. https://open-meteo.com/
6. https://apio.sh/apis/open-meteo
7. https://www.fabrico.io/blog/resin-prices-plastics-converters-tracker/
8. https://www.destatis.de/DE/Methoden/Qualitaet/Qualitaetsberichte/Preise/erzeugerpreise.pdf?__blob=publicationFile
9. https://genesis.destatis.de/datenbank/online/statistic/61241/table/61241-0003
10. https://www.mouser.com/en/api-search/
11. https://www.elastic.co/docs/reference/integrations/gdacs
12. https://open-meteo.com/en/pricing
13. https://nexar.com/api
14. https://exa.ai/blog/best-free-news-apis
15. https://www.aptuslegal.com/insights/aiacttransparency
16. https://www.hebtracon.de/wissen/b2b-kaltakquise-recht/
17. https://inrema.de/themen/telefonmarketing-kaltakquise-was-erlaubt-ist/
18. https://www.yagemi.de/blog/recht-compliance/kaltakquise-b2b-uwg/
19. https://www.k-online.com/en/Media_News/News/Polymerprice_Reports/Standard_Thermoplastics_April_2026
20. https://shop.bb-sensors.com/Temperatur/Temperaturfuehler/Einschraubfuehler/
21. https://ghi-gmbh.de/en/Technology/Tolerance-classes-Pt100/
22. https://valitrac.com/insights/equipment/pt100-classes-and-tolerances
23. https://www.diversifiedtech.net/knowledge-hub/temperature-measurement/what-is-a-pt100-rtd
24. https://fi.lappgroup.com/products/temperature-measurement-and-instrumentation/faq/what-are-the-pt100-accuracy-classes.html
25. https://www.reichelt.com/de/en/shop/product/screw-in_thermometer_pt100_-50_200_c_class_aa-225711
26. https://www.bmg-baumgart.de/Temperatur/Elektronische-Temperaturmessung/Widerstandsmessgeraete/Pt100-Einschraubfuehler-mit-Stecker-EN-175301/Pt100-Einschraubfuehler-4-20mA-150Grad-TR-100::721.html
27. https://www.bmg-baumgart.de/Temperatur/Elektronische-Temperaturmessung/Widerstandsmessgeraete/Pt100-Einschraubfuehler-mit-Stecker-EN-175301:::1_9_11_60.html
28. https://octopart.com/part/ifm-electronic/TA2502
29. https://www.industrialautomationparts.com/products/ifm-ta2502-temperature-transmitter-1
30. https://eltra-trade.com/products/ifm-electronic-ta2502
31. https://enicstra.com/product/ifm-efector-ta2502/
32. https://www.pe100plus.com/PE-Pipes/pe100/companies/r1016.html
33. https://www.chemorbis.com/en/premium-plastics-news/Global-petrochemical-shakeup-accelerates-with-EU-at-the-epicenter/2025/07/22/940782
34. https://www.soci.org/news/2025/7/dow-plans-european-ethylene-cracker-closure
35. https://chemweek.mydigitalpublication.com/articles/cracker-collapse-capacity-rationalization-ramps-up
36. https://www.tradingview.com/news/reuters.com,2025-07-08:newsml_IGB79D598:0/
37. https://www.intellinews.com/europe-s-petrochemical-collapse-plants-close-as-investment-heads-for-china-461036/
38. https://bioplasticsnews.com/2026/07/13/eu-basic-chemicals-production-is-collapsing/
39. https://www.krv.de/artikel/gesamte-wertschoepfungskette-der-kunststoffrohr-industrie-steht-unter-starkem-druck
40. https://www.bauinnung-kaufbeuren.de/aktuelles/news/news-archiv/kunststoffrohverband-erlaeutert-preisanstieg.html
41. https://www.bauinnung-nuernberg.de/fileadmin/news/20210331-KVR-Stellungnahme_zum_aktuellen_rohstoffmarkt.pdf
42. https://www.supplychaindive.com/news/resin-costs-plastic-manufacturers-industrial-buyer/605793/
43. https://www.douglascompany.com/pvc-supply-chain-disruptions-in-2021/
44. https://plasticseurope.org/wp-content/uploads/2023/05/Quarterly-Report-Q422.pdf
45. https://syntexamerica.com/blog/hormuz-crisis-week-3-pe-shortage-price-spiral-2026
46. https://trimlineresearch.com/the-price-of-plastic-full-research-note/
47. https://syntexamerica.com/blog/hormuz-crisis-week-2-oil-volatility-pe-supply-2026
48. https://www.as-kunststoffprofile.de/aktuelles/rohstoffpreise-kunststoffgranulat-2026.html
49. https://krv.de/rohstoffentwicklung-setzt-kunststofferzeuger-und-kunststoffrohrhersteller-unter-kostendruck/
50. https://fred.stlouisfed.org/series/PCU325211325211
51. https://alfred.stlouisfed.org/series?seid=PCU325211325211
52. https://cdn.standards.iteh.ai/samples/64619/c83d08655edb4a95a6434932af8f7111/SIST-TS-CEN-TS-1555-7-2022.pdf
53. https://www.dincertco.de/media/dincertco/dokumente_1/zertifizierungsprogramme/2-pfg-c-0426-werkstoffe-kunststoffrohrsysteme_anhang-a.pdf
54. https://www.teppfa.eu/wp-content/uploads/RP-EX-202410-21-New-requirements-and-testing-for-the-certification-process-of-PE100-RC-pipes.pdf
55. https://www.kunststoffe.de/a/news/krv-stellungnahme-zum-aktuellen-rohstoff-324306
56. https://www.destatis.de/DE/Themen/Wirtschaft/Preise/Erzeugerpreisindex-gewerbliche-Produkte/Methoden/Downloads/waegungsschema-erzeugerpreise-2021-pdf.pdf?__blob=publicationFile
57. https://mwvlw.rlp.de/fileadmin/08/Abteilung_2/8206/04_Rundschreiben/01_Stoffpreisgleitklausel/01_31.05.2022/Anleitung_zur_Genesis_Online-Datenbank.pdf
58. https://openbenchmarks.com/company-news/newsapi-pricing
59. https://zingu.ai/apis/gdacs.org:gdacs-api
60. https://news.ycombinator.com/item?id=46589849
61. https://www.destatis.de/DE/Themen/Wirtschaft/Preise/Erzeugerpreisindex-gewerbliche-Produkte/Methoden/Downloads/waegungsschema-erzeugerpreise-2021-pdf.pdf?__blob=publicationFile&v=5
62. https://circuitsherpa.com/compare/octopart
