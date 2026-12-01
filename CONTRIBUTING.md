# Contributing — plv-labs-website

## Credentials never enter this repository

Credentials live in exactly two places: `~/.hermes/.env` on your machine (local runs) and
the secrets of the service that runs the code (GitHub Actions secrets, Vercel environment
variables, Supabase / Fly / Asaas dashboards). Never in a tracked file, never in a commit
message, never in a test fixture.

What that means in practice:

- `.gitignore` ignores `.env`, `.env.*` (examples stay tracked), `key.properties`, `*.jks`,
  `*.keystore`, `*.p12`, `*.p8`, `*.mobileprovision`, `google-services.json`,
  `GoogleService-Info.plist` and service-account JSON. Keep them ignored. If a build needs
  one of those files, generate it from a CI secret or keep it on your machine.
- CI runs `Secrets Scan` (gitleaks) on every pull request and fails the PR when one of its
  commits contains a credential. Pushes to the default branch are scanned as well. The
  same workflow can be run by hand from the Actions tab to scan the whole history.
- `.gitleaks.toml` records the findings that already exist in this repository's history —
  accepted legacy, kept only so the scans above stay usable. It is not permission: never
  add an entry to hide a new secret.
- Optional local guard: run `git config core.hooksPath .githooks` once per clone to have the
  pre-commit hook check staged changes with the same rules (`brew install gitleaks` first).
  Turn it off with `git config --unset core.hooksPath`.

If a credential does reach a commit: rotate it first, then say which credential and where it
landed. Never rewrite history on your own — that is a founder decision.

<!-- secrets-guard: end -->

## Legal pages follow one manifest

`legal_standard.json` at the repository root is the single record of company, entity, CNPJ,
contact address and the privacy / terms / deletion URL of every product. The pages themselves
are the static HTML in `kiso/`, `orcamentozap/` and `payflo/` plus the three root pages.

- Change the standard in the manifest first, then bring the pages in line with it.
- Run `python3 -m unittest discover -s tests -v` before opening a pull request. The suite fails
  when a declared page is missing, when its body stops carrying the entity, the CNPJ or the
  contact, when a legal page names the other company, when a link points at an unpublished
  page, or when a placeholder is left behind.
- A new product needs a folder with the three pages and an entry in `legal_standard.json`.
  The suite fails on a product folder that the manifest does not list.

## Entity, canonicals and crawler signals

The home page is the entity record search engines and answer engines read: canonical, Open
Graph / Twitter tags, the `Organization` JSON-LD graph and the links to both products. The
legal pages must canonicalise to their own URL — pointing them at the home tells a crawler
they are copies of it.

- After changing any published page, run `python3 scripts/update_sitemap_lastmod.py` so the
  sitemap carries the real change date instead of a hand-typed one (`ls -l`-style dates lie,
  and a `lastmod` that never moves is a signal crawlers learn to ignore).
- `tests/test_seo_entity.py` fails when the home loses its canonical, its social tags or the
  JSON-LD graph, when a product link is dead or loses the `utm_medium=organic` parameters,
  when a legal page canonicalises to another URL, when `llms.txt` stops naming the entity and
  the products, or when a `lastmod` is older than the last change to the page.
- The social image is `og-image.png` (1200×630) and the entity logo is `logo.png`
  (512×512); both are checked in, so replacing them is a normal commit.

