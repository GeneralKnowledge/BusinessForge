# BusinessForge: specification summary

The full specification, with the review of the v1.0 plan, risks and legal notes, is [ixOS docs/research/business-to-app.md](https://github.com/GeneralKnowledge/ixOS/blob/main/docs/research/business-to-app.md). This page is the part this repository implements.

## The idea

Show a local business a working native preview of its own app on Reuben's iPhone, made from its public website, before it has agreed to anything. The preview is a concept, labelled "Concept preview, not an official app", never published.

Two markets share one platform (Reuben, 2026-11-28): service businesses, from their public website, and independent Shopify merchants, from their store's catalogue. Each gets its own template in the same preview. The Shopify plan and its stages are in [shop-preview.md](shop-preview.md); how the market is tested is in [shopify-validation.md](shopify-validation.md).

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
- `method` is how it was found: `jsonld`, `meta`, `html`, `css`, `feed` (a shop's own product list), `llm`, `manual`.
- `products` (optional, at most 60) are things the business sells: name, price (the cheapest option), a photo in the pack, a link to its own page on the store, description, and whether it is in stock. As with services, the preview shows only verified prices.
- `verified` is true only once a person has checked it. The preview hides unverified prices.
- Actions are `link` (an https page the business's own site links to: its own page or its booking provider's; the action's `source` is the business page that links there, and a person verifies it) or `contact` (`tel:`, `mailto:`). `live` is refused in version 0: nothing the app shows pretends to be a booking system.
- `preview.status` is `concept` until the business gives written consent (`approved` requires `consent: written`).

## Extraction

1. **Fetch** (done): the home page, obeying robots.txt, public addresses only, ports 80 and 443, 2 MB cap on every body, 20-request budget, 3 seconds between requests. The host is resolved once and the connection goes to that checked address (no DNS rebinding). Redirects are followed by hand and each hop goes through the same policy (same site or its www twin, that host's robots.txt, budget, delay). A robots.txt 5xx or network failure stops the fetch.
   The extractor connects directly, so it needs a machine with ordinary internet access (the laptop), not a cloud session behind a proxy.
2. **Read what is structured** (done): schema.org JSON-LD in any type form (`LocalBusiness`, `schema:LocalBusiness`, full URL), nested `@graph`, business subtypes such as `Plumber`, the most detailed entity when several are present (name, phone, email, address, sameAs, opening hours including comma-separated days), meta tags (description, theme colour), title.
3. **Draft** (done): a profile with every value unverified, plus `review.txt` listing them.
4. **Other pages** (done): up to 8 of the site's own pages whose link or path is about services, prices, membership, lessons, hours, contact or booking are read through the same fetcher. Their structured data and `tel:`/`mailto:` links fill gaps (never overwrite), and a link to a known booking provider (Fresha, Booksy, Treatwell, Phorest, Bookwhen, OpenTable and others) becomes the book action, sourced to the page that links it. The text read is kept in the pack (`pages/sN.txt`) for the reviewer.
   **Language model** (done, `--llm`, optional): one call reads services, prices, hours and contact details from those pages' text, which goes in as data, with no tools and a fixed JSON schema. Every item must cite a page and quote it word for word; an item whose quote isn't on that page, or whose price or times aren't in its quote, is dropped and listed in `review.txt`. Conflicting prices for one service are kept and flagged. Model values carry `method: llm` and stay unverified.
   **Shop** (done for Shopify): when the home page is a Shopify store, its public `/products.json` (up to 24 products) and each product's first photo are read through the same fetcher. Photos come from the store's own `/cdn/shop/...` address, never Shopify's CDN host, so the same-site and robots.txt rules hold; each photo is its own source, and a photo is kept only if its bytes are PNG or JPEG (what the preview reads). The currency comes from the page's `Shopify.currency`; without it, prices are left out. The request budget grows by one per product. `--products 0` skips it.
   **Not yet:** the logo, prices in PDFs or images, and pages that need JavaScript to show their text.
5. **Review:** a person checks every value and sets `verified`. Measure the minutes.
6. **Builder** (done, a private test tool): a web page on the laptop that runs steps 1 to 4 for an address and gives Device Lab an import link. See [builder.md](builder.md).

## Decisions

| | Decision | When |
|---|---|---|
| D2 | This repository: schema crate, extractor and docs only | Reuben, 2026-11-28 |
| D2b | The preview is a Device Lab module in ixOS, not a separate app (slots are full) | proposed; see the ixOS spec |
| D3 | Riding schools first, on the services template | proposed |
| D6 | Both markets; the first Shopify deliverable is a branded shopping preview from the public catalogue, with merchant-authorised sync only after the sales gate | Reuben, 2026-11-28 |
