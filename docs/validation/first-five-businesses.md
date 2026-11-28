# First five businesses: extraction results

The M0 trial (docs/spec.md): five real local business websites, each reviewed in under 15 minutes, with no wrong price or opening time left after review. This page records what the extractor found, and what is still unmeasured. The businesses are anonymised (A to E, by category): no names, addresses, URLs or staff details are kept in this repository. The packs and the named report are in the project's files.

## Run

| | |
|---|---|
| Date | 28 November 2026 |
| Extractor | 017ca5d (run 3), then c573a23 (run 3b, same answers through the fixed checks) |
| Reading step | No API key on the laptop, so Claude Code on the laptop read each pack's saved page text and wrote an answer in the `--llm` schema. `--answer FILE` put it through the same checks as a live answer. This measures what a Claude model reads from these sites and how the checks hold up; it does not exercise the API call |
| Model cost | £0 (no API calls) |
| Page budget | home page plus up to 8 same-site pages, 3 seconds between requests |

## Results (run 3b)

Accuracy is judged against the business's own pages as read; nobody has yet checked a value against the business itself.

| Business | Category | Contact | Services (priced) | Prices | Opening hours | Booking link | Values to review | Review time | Outcome |
|---|---|---|---|---|---|---|---|---|---|
| A | Hair and beauty | phone, email, address; address flagged (structured data and page text disagree); a second phone line lost (schema holds one) | 13 (2) | 2 correct, the rest not on the site in text | Tue to Sat, correct | missing (JavaScript button) | 25 | not measured | needs review time |
| B | Hair | phone, email, address | 0 | missing (price list is an image or widget) | Mon to Sat, correct | missing (JavaScript button) | 11 | not measured | needs work (no services) |
| C | Café bar | phone, email, address, social; postcode flagged (structured data and footer disagree) | 0 | missing (menus are linked documents) | Sun to Fri, correct; Saturday "till late" correctly left out | missing (JavaScript button) | 12 | not measured | needs work (no services) |
| D | Gym | phone, email; address dropped (the reading reworded it) | 5 (1) | 1 correct, the rest not published | every day, 24 hours, correct | missing (JavaScript button) | 20 | not measured | needs review time |
| E | Dental | phone, address, email | 13 (0) | none published | Mon to Fri with lunch break, correct | missing (JavaScript button) | 29 | not measured | needs review time |

Each run read the home page plus up to 8 same-site pages that discovery picked (services, prices, contact, about, booking); the per-site page counts weren't recorded, except that E read 8 once the duplicate page was removed. The next run records them.

**Totals:** services on 3 of 5 sites, opening hours on 5 of 5, prices on 3 of 31 services, booking links on 0 of 5. No kept price or opening time was found to be wrong against its page. Three likely-wrong addresses from structured data are now flagged for the reviewer rather than kept silently.

## What changed between run 3 and run 3b

Run 3 dropped 10 correct values through over-strict checks (a hyphenated service name, an email written "[at]", "Open 24/7") and read one page twice (with and without "www"). c573a23 fixed these, and run 3b keeps them. One service on E was dropped in 3b only because the saved answer cited a page number from before the duplicate page was removed; a fresh reading cites the right page.

## Not measured yet

- **Review time.** The acceptance test needs a person to review each profile against its site, timed. None has been done.
- **Correctness against the business.** The checks prove each value is on the business's own page, not that the page is current.
- **A live model run.** Run 3 used saved answers; the live API path has only the made-up-page test (README, "Release check").
- **One category.** These five are mixed. The first market is riding schools: three riding schools are the next cohort, recorded as a separate table here.

## Riding schools (next cohort)

Not run yet. Same columns as above.
