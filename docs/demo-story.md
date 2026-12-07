# Demo story: "Same market, two different requests"

The buyer sends two differently worded requests. The same pool of four fictional suppliers gives a different shortlist, negotiation and winner each time. On screen: priorities inferred from wording, a sourcing rule, a conflict question, a hard region filter, an escalation on authority (not price), a split plan ranked below a single supplier, and verified vs. assumed facts.

## Supplier pool

All four are fictional. The shortlists also hold two candidates that are never called: Czujniki (PL, 4 weeks make-to-order, no stock) and AutoSens Pro (premium €185 transmitter). Data: `data/mandate*.json`, `data/examples/*_run1*`, `*_run2*`; personas: `prompts/personas/`.

| | Who | Behaviour |
|---|---|---|
| **A** | Thermo-Sensorik GmbH, manufacturer, Baden-Württemberg | €41.90, can go down to €40.80. Offers **€39.50 only with a 2,000-unit/year framework contract** (outside the mandate ⇒ escalate). Only 300 units within 10 days, 500 within 14. €150 shipping; 2% Skonto at 10 days, net 30. |
| **B** | Messtechnik Vertrieb GmbH, distributor, Linz (AT) | €44.00, goes down to €43.20 with free shipping. 500 in stock, ships in 5 days. Net 30. |
| **C** | EuroComponents Online AG, catalogue supplier, Hamburg | Ships in 3 days. Opens at €49, goes down to €47.50, net 30. |
| **D** | Shenzhen TempTech Co., Ltd., manufacturer, China | €31.50 ex works. Sea freight 5+ weeks; air freight €900, 12 days. Asks for **30% prepayment**, drops it for +€1/unit. CE confirmed; RoHS declaration "available on request" (⇒ assumed). Duties ≈ 3% (assumed). |

## Run 1 – live, with voice: the challenge's example request, plus "as cheap as possible"

"Purchase 500 industrial temperature sensors (Pt100, class A, G1/2, 100 mm, 4–20 mA, M12, IP67). We need delivery within two weeks. Target price is €40 per unit, with a maximum budget of €22,500 including shipping. As cheap as possible."

1. Intake: "as cheap as possible" ⇒ cost priority 3 ⇒ a sourcing rule also searches low-cost regions, which is how D gets found; another prefers manufacturers (inferred, soft).
2. Conflict question in Telegram: "The cheapest suppliers ship by sea (5+ weeks), which breaks your 14-day limit. Allow air freight, or search the EU only?" The buyer taps **Allow air freight** (**EU only** would set `allowed_regions: ["EU"]`).
3. Selection: D, A, B are called. C is dropped: its €49 list price is above the €45/unit the budget allows.
4. Calls: D asks for prepayment ⇒ the buyer agent refuses (company policy, hard) ⇒ D drops it for +€1/unit and ships by air. A comes down to €40.80; when the agent mentions future volume, A offers €39.50 with a framework contract ⇒ "I need to check with my buyer." B comes down to €43.20 with free shipping.
5. Result: three ranked plans. **D recommended**, €17,637.50 landed (air freight, assumed 3% duties), score 7.44. A €20,550 (5.31; misses your €40 target), B €21,600 (4.35; fastest, 5 days). Gaps: D's RoHS declaration in writing, the duty estimate. Needs your decision: A at €39.50 (€19,900) with a framework commitment, still €2,262.50 more than D.

## Run 2 – a second request: urgent, DACH only

"Need 500 Pt100 sensors (…), urgently, for a critical production line. DACH suppliers only, max €48 per unit, delivery within 10 days."

1. Intake: delivery 3 and reliability 3 ⇒ weights shift towards delivery certainty; `allowed_regions: ["DACH"]` (stated, hard); a rule prefers distributors with stock and asks for a partial delivery first.
2. Hard filter, reasons shown: D (CN) and Czujniki (PL) are outside DACH; AutoSens is above the €48 cap.
3. Calls to B, C, A, shown from text-mode calls run beforehand and labelled as such; the new mandate and selection are shown live. A can deliver only 300 within 10 days (partial).
4. Result: **B alone recommended**, €21,600, 5 days from stock (8.19). Second: split A 300 + B 200, €21,360, saves €240 but two shipments and up to 10 days (6.92). Third: C, €23,750, fastest at 3 days (6.42).

