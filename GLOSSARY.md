# Procurement negotiation agent

An agent that turns a buyer's purchase request into supplier quotes, negotiated by voice inside fixed limits, and a recommendation a human approves.

## Request and limits

**Buyer**:
The person at our company who sends the purchase request and alone confirms the mandate and approves the order.
_Avoid_: User, customer

**Mandate**:
The buyer's request turned into limits and wishes the agent must negotiate inside.
_Avoid_: Brief, requirements, order

**Hard limit**:
A mandate constraint that excludes a supplier or escalates to the buyer when broken.
_Avoid_: Must-have, requirement

**Soft preference**:
A mandate constraint whose miss costs score and is shown as a deviation, never excludes.
_Avoid_: Nice-to-have, wish, target (as a general term)

**Provenance**:
Where a mandate value came from: stated by the buyer, a company or category default, or inferred by a sourcing rule.
_Avoid_: Source (reserved for facts)

**Priority**:
How much the buyer cares about one scoring criterion, 0–3, read from the request's wording.
_Avoid_: Weight (weights are derived from priorities)

**Sourcing rule**:
A written rule that turns priorities and hard limits into search queries, inferred soft preferences, the lever order or a conflict question.

**Region group**:
A named set of countries in `data/regions.json` (EU, DACH, Asia, sanctioned, …) that region limits may use instead of single countries.
_Avoid_: Area, zone

**Conflict**:
A clash between mandate constraints that the buyer must resolve before the search starts.

**Category profile**:
Everything that depends on the product category: its defaults, research checks, call questions and import data.
_Avoid_: Product type, vertical

**Company policy**:
Defaults that apply to every request, whatever the category.

## Suppliers and calls

**Candidate**:
A supplier found by research, before or after being chosen for a call.
_Avoid_: Lead, vendor

**Persona**:
A fictional supplier voice agent that stands in for a candidate in the demo.
_Avoid_: Supplier bot, fake supplier

**Fact**:
A claim about a candidate or offer, labelled verified (with a source) or assumed.
_Avoid_: Data point, info

**Lever**:
A concession the buyer agent may ask for, in the order the mandate lists them.

**Offer**:
What a supplier is willing to deliver, at which price and terms, as it stands at a point in a call.
_Avoid_: Quote (a quote is the written offer after the call)

**Escalation**:
Handing an offer to the buyer because it breaks a hard limit or needs authority the agent lacks.

## Plans and approval

**Landed cost**:
Total cost of an order delivered to our site: goods plus shipping plus duties, minus early-payment discount if taken.
_Avoid_: Price, total price

**Plan**:
One way to fill the order: a single supplier, or a split across two.
_Avoid_: Option, scenario

**Split**:
A plan that divides the quantity between two suppliers, built only when the cheaper supplier cannot deliver the full quantity in time.

**Deviation**:
A soft preference a plan misses, labelled with that preference's provenance.

**Needs decision**:
A plan or offer that breaks a hard limit: shown to the buyer, never recommended.

**Recommendation**:
The ranked plans with their explanation, sent to the buyer for approval.

**Purchase order (PO)**:
The draft order document, one per supplier, created only after the buyer approves.
