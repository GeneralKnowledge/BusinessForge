# BusinessForge

Turn a local business's public presence into a verified business profile, and show the business a native iPhone preview of its own app, built on [ixOS](https://github.com/GeneralKnowledge/ixOS).

The specification is [ixOS docs/research/business-to-app.md](https://github.com/GeneralKnowledge/ixOS/blob/main/docs/research/business-to-app.md); [docs/spec.md](docs/spec.md) is this repository's summary of it. Until the sales test (milestone M2) passes, this repository holds only:

| Path | What |
|---|---|
| `crates/business-profile` | The profile schema (version 0) in Rust: types, the validation rules, `export-schema` and `validate-profile` |
| `schemas/business-profile.schema.json` | The JSON Schema exported from the crate. Generated; never edit it by hand |
| `extractor/` | `businessforge-extract`: drafts a profile from a website's home page (Python); `businessforge-builder`, a private web page on the laptop that turns an address into an importable pack ([docs/builder.md](docs/builder.md)) |
| `fixtures/` | Made-up example profiles. Never a real business |
| `docs/` | The spec summary and decisions |

No server, database, dashboard or integrations until the gate. The one exception is the builder, a private test tool on Reuben's tailnet (his go-ahead, 2026-11-28). The iPhone preview lives in ixOS (`examples/business-preview`, hosted by Device Lab) and depends on `business-profile` by git.

## Using it

```bash
# Draft a profile (nothing in it is verified)
cd extractor && python3 -m venv .venv && .venv/bin/pip install -e '.[test]'
.venv/bin/businessforge-extract https://example.com/ --category riding_school --out /mnt/project-files/businessforge/packs/example

# Check it against every rule, and list what a person must still review
cargo run -p business-profile --bin validate-profile -- /mnt/project-files/businessforge/packs/example/profile.json
```

Packs of real businesses hold their content and staff details: keep them in the project's files, never in this repository (`packs/` is ignored).

## Checking your work

```bash
cargo fmt --all --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace
cargo run -p business-profile --bin export-schema -- --check schemas/business-profile.schema.json
cd extractor && .venv/bin/pytest -q
```

The tests are offline. One optional test makes a real model call on a made-up page (a few pence): `BF_LIVE_MODEL=1 ANTHROPIC_API_KEY=... .venv/bin/pytest -q tests/test_live_model.py`.

### Release check (by hand)

Before calling a change to the model step stable (a new model, prompt or answer schema), run the live test above and record the date, model and result in the PR. It checks that the request, structured output and streaming work together, that the prices and hours of the made-up page come back, and that every value kept cites the page and quotes it. CI never runs it, so ordinary runs stay offline and free.

## What `--llm` sends

With `--llm`, the text of every page the extractor read, and each page's address without its query string or fragment, goes to Anthropic's API in one request. Nothing else does: no credentials, no other files. Use it only on a business's public pages. Without `--llm` (or with `--answer FILE`, which replays a saved answer) nothing leaves the machine except the page fetches themselves.
