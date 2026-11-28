# BusinessForge: specification summary

The full specification, with the review of the v1.0 plan, risks and legal notes, is [ixOS docs/research/business-to-app.md](https://github.com/GeneralKnowledge/ixOS/blob/main/docs/research/business-to-app.md). This page is the part this repository implements.

## The idea

Show a local business a working native preview of its own app on Reuben's iPhone, made from its public website, before it has agreed to anything. The preview is a concept, labelled "Concept preview, not an official app", never published.

## Milestones

| | What | Where | Exit |
|---|---|---|---|
| M0 | Profile schema v0 and the extractor; drafts for 5 real sites, reviewed | this repository | each reviewed in under 15 minutes, no wrong price or opening time left |
| M1 | Business Preview: the "services business" template in Device Lab | ixOS `examples/business-preview` | about 10 minutes of phone checks pass |
| M2 | Show it to 5 businesses (at least 3 of one kind) | Reuben | **Gate:** at least 2 ask for a paid next step |
| M3 onward | First paid offer, then server, dashboard, integrations, client apps | after the gate | decided then |

## The profile (version 0)

Defined in `crates/business-profile`; JSON Schema in `schemas/`. Every value is a field:

```json
{ "value": "Private lesson (30 min)", "source": "s3", "method": "html", "confidence": 0.9, "verified": false }
```

- `source` is an id in `sources` (the page and when it was fetched). Every id must resolve.
- `method` is how it was found: `jsonld`, `meta`, `html`, `css`, `llm`, `manual`.
- `verified` is true only once a person has checked it. The preview hides unverified prices.
- Actions are `link` (opens the business's own https page) or `contact` (`tel:`, `mailto:`). `live` is refused in version 0: nothing the app shows pretends to be a booking system.
- `preview.status` is `concept` until the business gives written consent (`approved` requires `consent: written`).

## Extraction

1. **Fetch** (done): the home page, obeying robots.txt, public addresses only (checked again on each redirect), ports 80 and 443, 2 MB cap, 20-page budget, 3 seconds between requests.
2. **Read what is structured** (done): schema.org JSON-LD (name, phone, email, address, sameAs, opening hours), meta tags (description, theme colour), title.
3. **Draft** (done): a profile with every value unverified, plus `review.txt` listing them.
4. **Next:** follow a few same-site links (services, prices, contact, booking), detect the booking provider, download the logo, and have a language model fill services and prices from page text, citing the page for every value and leaving gaps empty. Conflicting values (two prices for one lesson) are flagged, never resolved silently.
5. **Review:** a person checks every value and sets `verified`. Measure the minutes.

## Decisions

| | Decision | When |
|---|---|---|
| D2 | This repository: schema crate, extractor and docs only | Reuben, 2026-11-28 |
| D2b | The preview is a Device Lab module in ixOS, not a separate app (slots are full) | proposed; see the ixOS spec |
| D3 | Riding schools first, on the services template | proposed |
