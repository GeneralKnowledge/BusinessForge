# Shopify: product and market validation plan

Reuben, 2026-11-28. The plan is a native customer experience for independent Shopify merchants. Shopify stays the source of truth for products, prices, stock, orders and checkout, and BusinessForge adds the customer experience. This document says what has to be true for that to be a business, and how Stage 3 ([shop-preview.md](shop-preview.md)) tests it.

## 1. The market already has app builders

Shopify "store to app" builders are an established category. All prices below are in USD, as published in late 2026. They come from a vendor's comparison page and from a third-party review site, and the two disagree in places, so treat them as ranges, not quotes.

| Builder | Monthly price, from | Notes |
|---|---|---|
| MageNative | $99 (Starter, push capped) to $249 | Sync, app-only discounts, loyalty integrations |
| Shopney | $149 to $1,299 | Push and back-in-stock alerts from the first plan |
| Vajro (Superfans) | about $149 to $1,000 | Templates, live selling, 70+ integrations |
| Plobal | free + 3% of app sales, then $199 to $1,199 | Push on every plan |
| Appbrew | free plan, then $199 to $1,099 + usage | Wishlists, search, an AI assistant |
| Tapcart | $250 to $2,850 (sources disagree) | Editor, Klaviyo push, analytics; the market leader |
| MobiLoud | about $399 to $1,499, plus setup | Wraps the existing site, done for you |

Sources: [MobiLoud's comparison](https://www.mobiloud.com/comparisons/tapcart-vs-vajro-vs-mobiloud) (vendor-written) and [WiserReview's Tapcart alternatives](https://wiserreview.com/blog/tapcart-alternatives/) (third party).

**What this means for us:**
- The features merchants pay for are retention features: push notifications (back in stock, abandoned basket, launches), app-only discounts, loyalty and reviews through existing Shopify apps (Klaviyo, Yotpo, Smile.io, Judge.me), wishlists, and live selling. A catalogue alone is not a product.
- The norm is that the app is listed in the **merchant's own** Apple and Google developer accounts, and the builder submits it for them. That is the "merchant-owned app" model, and it avoids Apple 4.2.6's problem with template apps submitted under one developer account. It also means the merchant pays Apple's $99 a year and takes part in review.
- The entry price is about $100 to $250 a month, and that buys a do-it-yourself editor. Below that there is little.

## 2. Where BusinessForge could be different

We should not compete on editor features with Tapcart. These four things are candidates, and they are what the merchant interviews test:

1. **Made before they ask.** We arrive with a working preview of their own store on an iPhone, in their brand, before they have done anything. No builder sells this way. It is the BusinessForge sales motion, and it costs us minutes per store.
2. **Done for you, priced for small shops.** The target is independent UK specialists turning over roughly £100k to £1m a year, for whom $150 to $500 a month plus their own time is too much. We'd charge within the pricing hypotheses in shop-preview.md (£19 to £99 a month) and keep our own effort per store small through extraction, theme matching and verification.
3. **Specialist depth.** Equestrian, outdoor, hobby and beauty shops have repeat buyers and expertise. Guides, sizing help, saved sizes, back-in-stock alerts and seasonal collections fit them better than a generic grid.
4. **Truthful by design.** Every value has a source, prices are clearly a snapshot until synchronised, and the merchant verifies what is shown. That is a smaller point, but a trust point for careful merchants.

**What we won't claim:** cheaper Tapcart features, or "an app in minutes". Others already say that.

## 3. Why would a customer install it?

A merchant buys only if their customers will use it. The reasons, in the order we'd test them:
1. **Back-in-stock and restock alerts** for things they buy repeatedly: feed, bedding, supplements, consumables. This is a high-intent, consented notification.
2. **Saved sizes and a wishlist**, for riding wear, boots and rugs.
3. **Members' prices or early access**, using the merchant's existing discount codes. No checkout of our own.
4. **Guides and new arrivals** from the merchant, as editorial content.

Stage 3 asks merchants which of these their customers already ask for, and how many repeat customers they have. A shop with few repeat buyers is not a fit.

## 4. Distribution: decide at the end of Stage 3, not now

| Model | For | Against |
|---|---|---|
| **A. Merchant-owned app** (the industry norm) | Their brand on the App Store; 4.2.6-compliant | Merchant needs an Apple developer account ($99 a year) and takes part in review; we need a paid Apple team |
| **B. One BusinessForge app, many shops** | One review; cheap to run | Not "their app"; harder to sell; customers must find the shop inside it |
| **C. No app: managed presence** | No App Store at all; a web experience plus a maintained catalogue | Weaker pitch; less differentiated |

The leading candidate is A, which competitors have shown works. C is the low-cost fallback offer. We ask merchants which they would pay for. Nothing is promised before then.

## 5. Revenue model (hypotheses to test)

- **Setup:** the preview is free. Setup when they buy is £0 to £250, depending on how much we customise.
- **Monthly:** £49 to £99 for a merchant-owned app with sync, alerts and wishlists. £19 to £39 for managed presence (C).
- **Our costs per merchant:** a paid Apple organisation team for us (£79 a year), App Store review time, synchronisation hosting (Stage 4), support hours. These are counted in Stage 3 before a price is fixed.
- **Rough break-even:** 20 merchants at £59 a month is about £14k a year. That is a side business, not a company. A company needs about 100+ merchants or a higher tier, which is why the retention features matter.

## 6. Stage 3 protocol: five merchant demonstrations

**Who:** five independent UK Shopify merchants, at least three in one niche (equestrian first: 1st Choice is the first candidate), each with repeat customers.

**Before:** extract and verify their store, match the theme, and import the pack. Record the minutes each step takes.

**In the meeting (15 minutes):**
1. Hand them the phone with their own store as an app. Watch, and don't explain.
2. Ask: "What would make your customers open this rather than your website?"
3. Show back-in-stock and saved sizes as mock-ups, and ask which their customers ask for.
4. Ask about distribution: would they want their own App Store listing (A), a shared app (B), or a maintained catalogue with no app (C)?
5. Ask about price: "Would you pay £X a month?" Give one price per merchant, rotating £29, £59 and £99.

**Record for each merchant:** the reaction in their own words; repeat-customer share; current tools (Klaviyo, loyalty apps); preferred model; stated price; whether they ask for a paid next step.

**Gate (unchanged):** at least two of the five ask for a paid next step. Then Stage 4 (merchant-authorised sync) starts. Below that, the findings decide whether to pivot the offer (to C, or a different niche) or stop.

## 7. Technical checks before the demonstrations

- [x] Public catalogue extraction, verified on a real store (1st Choice, 2026-11-28: 24 products, 84 options, 42 photos, 2½ minutes, no keys).
- [x] From price among options for sale; currency only when every signal on the page agrees and the display isn't converted.
- [ ] Three real stores on different themes, compared side by side with the storefront. Results go in project files, never in the repository.
- [ ] Theme tokens applied in the preview, and screenshots of the store's Home next to the app's.
- [ ] Shop Preview compiled and checked on the iPhone.
- [ ] **Storefront API comparison.** Shopify documents tokenless access to its Storefront API (GraphQL) for products and collections. Unlike `/products.json`, it gives prices with their currency and gives collections. Bot protection applies to automated requests. Try both on the three stores, and switch if the Storefront API is as reliable. The fetcher's rules (robots.txt, budget, delay) still apply.
