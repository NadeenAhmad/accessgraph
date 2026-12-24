# AccessGraph controlled SPA benchmark, release 1.1.0

This package contains 304 cases: the 300 researcher-accepted cases of release
1.0 and four backward transition-dependent cases added in release 1.1.0. It is released
under the Creative Commons Attribution 4.0 International license (CC BY 4.0,
https://creativecommons.org/licenses/by/4.0/), including its screenshots,
captions, narration, videos, and associated semantic-context evidence. The
narration of the extension videos was synthesized with Piper TTS (voice
en_US-ljspeech-high, LJ Speech dataset, public domain). The manifest's
`redistribution_permission` field records the license.

Release 1.0.1 makes the ground-truth rationales easier to read without changing
case membership, expected judgments, captured evidence, taxonomy, or statistics.
The researcher acceptance and production evaluation records still refer to the
original 1.0.0 release; they do not hash the revised annotations. This release's
annotation digest is recorded in dataset-manifest.json.

Release 1.1.0 adds four backward transition-dependent cases (tm-sem-115,
cp-sem-074, co-sem-141, co-sem-142): a heading on the screen reached by an
action names a different task, course, product or card than the action and the
preceding screen show, while the new screen alone looks consistent. Their seeded
and clean runs differ only in that heading (see `additions_1_1_0` in
validation-summary.json). The manifest's verification block and acceptance
commit still describe the 300 cases of release 1.0.x; `additions` lists the new
cases. The two Checkout cases use their own clean profiles
(checkout-co-sem-141-clean, checkout-co-sem-142-clean), so the ordinary Checkout
application and the evidence of all other cases are unchanged.

## Reading the data

- `cases.jsonl` is the authoritative membership. Each row gives the case ID,
  application, taxonomy type, graph dependency, target locators, and clean
  and seeded run directories with the selected focal state IDs.
- `annotations.jsonl` gives the expected targeted judgment on each side and
  the reviewed rationale. Join the two files by `case_id`.
- Under each run, `states/<state>/` contains `dom.html`,
  `aria_snapshot.json`, `accessibility_context.json`, and `screenshot.png`.
  `graph.json` and `transitions.json` are the original retained files. Raw
  artifacts may mention historical paths or resource URLs; these are not
  package locators. Inspect recorded HTML as data, not executable webpages.
- `graph_context` binds observed actions, source and destination states,
  and independent or transformed clean reference evidence. Do not infer the
  benchmark action from the reference action.
- `multimedia` binds both caption tracks, authored narration evidence, and
  the exact original video. Resolve ordinary paths relative to this dataset.
  The Checkout video is reused from the containing repository. Resolve root=repository from the parent of this dataset directory and verify the stated SHA-256. This repository view is not standalone; the separate local package includes the video.
- The manifest names the release and schema version, supplies app labels,
  and pins the recorded acceptance and verification identity. Statistics
  are generated from case rows. `checksums.sha256` hashes every shipped file
  except itself; any repository-scoped asset has its own digest in the case
  record. No crawler, app launch, or study viewer is needed to inspect it.

## Evaluation modes

For end-to-end evaluation, use states discovered by the crawler in that run.
A case the crawler failed to reach stays missed; do not use saved evidence to
rescue it when reporting end-to-end detection performance.

For offline semantic evaluation, use the saved evidence independently of
crawler coverage and report those results separately. The same captures
support failure analysis across state discovery, evidence extraction,
candidate generation, and semantic judgment.

## Scientific scope

This is a selected, seeded controlled benchmark, not an estimate of
real-world violation prevalence. Technical PASS is not unbiased detection
accuracy. Clean means no violation of the targeted condition, not full
accessibility compliance. Isolated-state judgments can still require
interaction to reach the state. Candidate recovery was retained, not
rescored; AI-assisted assessment is distinct from human maintainer decisions.
The manifest records the two Finance exclusions and two Booking replacements.
Raw artifacts can reveal answers; separate annotations alone do not make
an experiment blinded.

## Extending the benchmark

Add a stable case ID, a corresponding annotation, and clean/seeded
captures; add graph or media bindings only as needed. Reuse an existing
application and type or add the appropriate manifest or taxonomy entry.
Validate and accept the case before publishing a new immutable release.
Regenerate statistics and hashes from that release's case collection.
Keep old releases and their evidence digests resolvable.
