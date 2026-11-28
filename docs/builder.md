# Pack builder (web page)

Reuben, 2026-11-28: "a web based app builder is the way to go". For the test, the page builds a **pack**, not an app. The laptop signs with a free Apple team, so an app it builds installs only on Reuben's own phone and expires after 7 days. Device Lab already imports a pack from an address, so a pack gives a branded preview on his phone in minutes with no rebuild. Merchants getting it on their own phones (TestFlight with a paid team, or their own App Store listing) waits until the demonstrations show they want it ([shopify-validation.md](shopify-validation.md), section 4).

This is the first server in the repository, with Reuben's go-ahead. It stays a private test tool: no accounts, no database, no public address.

## What it does

1. You type a business's https address and choose a category (shop by default).
2. The laptop runs the extractor in a child process, one run at a time, at most 5 waiting. It runs with no language model and no API key, through the usual fetcher and its rules.
3. If `--validator` names the `validate-profile` binary, the pack must pass it.
4. The pack is zipped with its files at the zip's root, and the page shows its import address.
5. "Accept every value for a demo" is a person's choice to mark every value verified without checking each one, as for the First Choice demo. ACCEPTED.txt in the zip says so and lists the values. The pack stays a concept.

Runs and packs live in the `--packs` folder, outside the repository. A run cut short by a restart is marked failed.

## Running it on the laptop

```bash
cd ~/BusinessForge && git pull
cargo build --release -p business-profile --bin validate-profile   # through `forge queue run` on the shared laptop
cd extractor
PYTHONPATH=src python3 -m businessforge_extract.builder \
  --packs ~/businessforge-packs/builder \
  --validator ../target/release/validate-profile \
  --public-url https://<laptop>.<tailnet>.ts.net:9444/
tailscale serve --bg --https=9444 http://127.0.0.1:8765
```

It listens on 127.0.0.1 only; `tailscale serve` puts it on the tailnet with https. Never use `tailscale funnel` for it: anyone who reaches the page can start runs.

## Safety

- Addresses must be https with a domain name: no IP addresses, ports or credentials. The fetcher then allows public addresses only and obeys robots.txt.
- A form posted from another site is refused (Origin check).
- The log records only the request path, never the address typed.
