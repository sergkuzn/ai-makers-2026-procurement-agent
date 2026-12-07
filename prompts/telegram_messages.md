# Telegram Message Templates

---

## 1. Mandate Confirmation (`intake`)

```text
📋 *Procurement Mandate — Please Confirm*

*Request:* {{qty}} × {{item_spec}}
*Ship to:* {{ship_to}}

*MUST (Hard limits — break ⇒ exclude / escalate):*
{{#must_items}}
• {{label}}: {{value}} _{{source_tag}}_
{{/must_items}}

*PREFER (Soft targets — scored):*
{{#prefer_items}}
• {{label}}: {{value}} _{{source_tag}}_
{{/prefer_items}}

*WE ASSUMED (Company policy & sourcing rules):*
{{#assumed_items}}
• {{label}}: {{value}} _{{source_tag}}_
{{/assumed_items}}

*Priorities:* {{priorities_summary}}

Tap *Confirm* to start supplier research, or reply with any correction.
```

---

## 2. Conflict Question (`intake`, one per conflict, sent after the mandate)

```text
⚠️ *Your requirements clash*

{{explanation}}
```

Buttons: one per resolution, labelled exactly as in the mandate's `conflicts[].resolutions` (demo: *Allow air freight* / *EU only*).

<!-- TODO (Content, C9): call list, recommendation with approve/reject, approval confirmation. -->
