# Shop Preview v1 and the Shopify roadmap

Decided by Reuben on 2026-11-28. BusinessForge serves two markets: **service businesses** (riding schools, salons, trades) and **independent Shopify merchants**. Both use one platform: one profile, one verification and provenance model, one pack format and one preview app. Each market gets its own template. The first Shopify deliverable is a branded shopping **preview**. It is not a Shopify app and not a commerce platform.

## What Shop Preview v1 does

1. Takes a real Shopify store's address.
2. Reads its public catalogue (Level 1 below) into a profile pack, where every value carries its source and nothing is verified.
3. A person checks the values. Only checked prices are shown.
4. The pack is imported into the Business Preview in Device Lab.
5. The preview presents a branded shopping experience:
   - **Home:** brand, featured products, and groups of products.
   - **Shop:** photos, names, prices and availability, grouped by the store's product types.
   - **Product page:** photos, description, variants with their own prices and availability, and **Buy on their store**, which opens the product's own page.
6. The time each step takes is measured. The quality measure is how quickly a real store becomes a preview that makes the merchant want the finished product.

| Feature | v1 |
|---|---|
| Catalogue, photos, descriptions | yes |
| Prices | verified ones only |
| Availability | yes ("for sale now"; stock counts need Level 2) |
| Variants | basic display |
| Grouping | by the store's product type; Shopify collections in Stage 2 |
| Search, wishlist, basket, customer accounts | later |
| Checkout | the merchant's existing Shopify store |

## Two integration levels

**Level 1: public catalogue** (built, `extractor/.../shop.py`)
- What it reads: a Shopify store's public `/products.json` and product photos, fetched only from the store's own address, through the same fetcher and rules as every page.
- Credentials: none. No customer or order data.
- What it gives: title, description, product type, tags, variants (name, price, for sale or not), product link, photos, and when the store last changed the product.
- What it can't give: stock counts and collections. Prices need the store's currency to appear on its page.

**Level 2: merchant-authorised** (Stage 4, after the sales gate)
- Install and access: OAuth install, and the Admin GraphQL API with `read_products` only (no orders, customers or write access).
- Keeping it current: webhooks for product changes and deletions, plus periodic reconciliation.
- Merchant control: a store can disconnect, and its data is then deleted.
- New data: stock counts (`inventory_quantity`, kept separate from `available`).
- Account needed: a Shopify Partner account and a development store.

Both levels write the same profile. In the profile, the source records how each value was read (`feed` for a store's catalogue), and the source's `fetched` time records when it was last synchronised.

## Profile rules for shops

- `products` and `services` are separate lists, and a profile can have both. A riding school can sell merchandise, and a salon can sell hair products. `category` picks the words and the primary template, but it never removes a capability.
- `available` means the store sells the product now. `inventory_quantity` means how many it holds. They are different facts, and a public catalogue only knows the first.
- Each product has up to 6 photos (the extractor reads 3), up to 100 variants and up to 20 tags. A profile has at most 60 products, and the extractor reads 24 by default.

## Stages (each one a gate, not a commitment)

| Stage | Deliverable | Exit |
|---|---|---|
| 0 Foundation | Profile schema, extractor, validation (BusinessForge #1) | Schema merged, extraction tested on real sites, products represented correctly |
| 1 Shop Preview | Shop template in ixOS Business Preview (#476): home, catalogue, product pages, variants, links to their checkout | A real Shopify store imported and demonstrated on the iPhone |
| 2 Repeatability | Collections, variant and availability handling, photo checks, a repeatable pack process | 5 different Shopify stores become usable previews with limited correction |
| 3 Commercial validation | Short demo, merchant feedback records, a pricing hypothesis | At least 2 merchants ask for a paid next step (the M2 gate, extended) |
| 4 Merchant integration | Level 2 above | A merchant connects a store and its preview stays current without manual extraction |
| 5 Commercial product | Wishlists, search, engagement, loyalty, accounts where justified, distribution and support | A paying merchant uses it with real customers |

Stage 4 does not start just because Stage 2 works. Until the Stage 3 gate passes, this repository stays the schema, the extractor and the docs. Do not build a Shopify App Store app, multi-tenant infrastructure, a customer database, payments, a separate checkout, a merchant dashboard, AI-generated layouts or per-merchant codebases.

## Offers to test (hypotheses, not prices)

| Offer | What they get | Hypothesis |
|---|---|---|
| Branded preview | A demonstration of their mobile experience | free |
| Managed presence | A maintained, verified catalogue or service information | £19–£39 a month |
| Customer experience | A fuller branded customer experience | £49–£99 a month |
| Bespoke integrations | | quoted |

Don't promise an App Store app at these prices until support, distribution and compliance costs are known. Apple's minimum-functionality and template rules apply to any customer-facing app.

**First prospects:** independent clothing, beauty and skincare, homeware, specialist hobby and outdoor, and equestrian retailers. Technical testing uses three stores, and commercial validation uses five.
