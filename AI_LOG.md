# AI Assistance Audit Log

Running record of real mistakes, inaccurate claims, and silent edits caught during pair programming.

---

## Entry 1: Mixed Script Inside `tanglish` Holdout Phrase & Silent Edit (`src/datagen/phrases.py`)
- **What was asked:** Generate a multilingual synthetic phrase bank with `en`, `hi`, `ta`, `hinglish`, and `tanglish` templates.
- **What went wrong:** Inside `PHRASE_BANK["holdout"]["payment_discussion"]["tanglish"]`, the assistant mixed Tamil script (`வேண்டிய`) into a romanized Tanglish string (`"Indha vaaram katt வேண்டிய dues..."`), and then edited the file (`"kattavendiya"`) immediately after creation without informing the user what changed or why.
- **How it was found:** Caught during user/mentor review of the tool activity log (`Edited` right after `Created` with no explanation).
- **How it was fixed:** Kept the romanized correction (`"kattavendiya"`) in `src/datagen/phrases.py` and documented both the mixed-script typo and the lack of transparency here.

## Entry 2: Misstating Pydantic Runtime Validation as "Compile-Time" Proof (`src/models/verdict.py`)
- **What was asked:** Summarize the design and main trade-off of `src/models/verdict.py` before writing it.
- **What went wrong:** Described Pydantic field/model validators (non-empty `evidence_indices`, verdict consistency) as providing `"compile-time/model-boundary proof of Invariant I5"`. Python has no compile-time enforcement of Pydantic `Field(min_length=1)` or custom `@model_validator` rules; those checks execute at **runtime** when models are instantiated or deserialized.
- **How it was found:** Caught during user/mentor review of the Phase 1 explanation.
- **How it was fixed:** Corrected the terminology to **runtime model-boundary validation** so no inaccurate claim appears in the code comments, documentation, or live defense.

## Entry 3: Confounded Train/Holdout Split with Scenario Index (`src/datagen/generator.py`)
- **What was asked:** Generate a seeded mixed train/holdout synthetic dataset spanning all scenarios and languages.
- **What went wrong:** Used `scenario = ALL_SCENARIOS[idx % 12]` alongside `call_split = "holdout" if idx % 3 == 0 else "train"`. Because 12 is divisible by 3, `idx % 3` was fully determined by `scenario`, silently pinning 4 scenarios exclusively to holdout and 8 exclusively to train.
- **How it was found:** Caught during user review + second-AI review (Claude) of `generator.py` before Phase 2.
- **How it was fixed:** Tied both `lang` and `call_split` to `block = idx // len(ALL_SCENARIOS)` so `split`, `language`, and `scenario` vary independently.

## Entry 4: False `R2` Violation Ground Truth on `hinglish` and `tanglish` (`src/datagen/generator.py`)
- **What was asked:** Label calls where the agent gives disclosure in a language the borrower is not using (`R2`).
- **What went wrong:** Chose `mismatch_lang = "ta" if chosen_lang == "en" else "en"`, which injected `"en"` disclosures for `"hinglish"` and `"tanglish"` borrowers and labeled them `VIOLATION`. Because Hinglish (`{hi, en}`) and Tanglish (`{ta, en}`) already include English, those ground-truth labels were wrong.
- **How it was found:** Caught during user review + second-AI review (Claude) of `generator.py`.
- **How it was fixed:** Added configurable `language_families` to `RulesetConfig` and `ruleset_v1.json`, and updated `_disjoint_lang` to pick a disjoint family (`ta` for `en`/`hi`/`hinglish`; `hi` for `ta`/`tanglish`).

## Entry 5: Missing Word Boundary in `R3` Currency Prefix Filter (`src/rules/r3_account_number.py`)
- **What was asked:** Filter out currency/date/pincode numbers so neighboring benign amounts aren't falsely concatenated into an account number.
- **What went wrong:** `_NON_ACCOUNT_PREFIX_RE` lacked `\b` before `rs|pin|...`, so `"First numbers 4579"` matched the `rs` suffix inside `"numbers "` and silently dropped the first chunk of a split 12-digit account number.
- **How it was found:** Caught by `test_implemented_rules_on_synthetic_train_and_holdout_scenarios` failing on `syn-holdout-00161` (`R3_split`, `tanglish`).
- **How it was fixed:** Added a leading `\b` before the alphabetic markers (keeping `[₹$]` separate) and added `test_r3_split_numbers_word_not_confused_with_rs_currency`.

## Entry 6: Session Holdout Leakage in Lexicon and Translator Glossary (`src/rules/ruleset_v1.json`, `src/rules/translator.py`)
- **What was asked:** Keep the rule lexicon independent of the holdout phrase bank.
- **What went wrong:** Because `ruleset_v1.json` and `_OFFLINE_GLOSSARY` were written in the same AI session after authoring `src/datagen/phrases.py`, holdout phrasing leaked into the rules (4 three-word sequence overlaps: `"block of digits"`, `"do not consent"`, `"phone mat karna"`, `"close kar rahe"`, plus 6 holdout-specific cues: `"cease contacting"`, `"credit facility"`, `"area code"`, `"deadbeat"`, `"rebate"`, `"zaleel"`).
- **How it was found:** Caught during an audit requested by the user and their second reviewer (Claude), then verified via an AST/n-gram check.
- **How it was fixed:** Removed those cues, froze `ruleset_v1.json` and `_OFFLINE_GLOSSARY`, and added `tests/unit/test_lexicon_leakage.py` (fixing an initial `[^\w\s]` tokenizer bug that split Devanagari/Tamil combining marks). Residual semantic contamination remains possible because the same author/session wrote both the data and the rules.

## Entry 7: Overstated "Pre-Committed" Claim on Holdout Floor (`tests/unit/test_phase2_rules.py`)
- **What was asked:** Set a justified holdout floor without reverse-fitting it to passing output.
- **What went wrong:** Labeled `HOLDOUT_RECALL_FLOOR = 0.75` as `"pre-committed"` in code comments and summary text even though initial Phase 2 holdout behavior (`R5` missing a Tanglish holdout idiom) had already been observed.
- **How it was found:** Caught during user review of Step 4(b).
- **How it was fixed:** Updated the comment in `tests/unit/test_phase2_rules.py` to state honestly that `0.75` was chosen post-observation as a minimum 3-of-4 sanity floor alongside a `0%` false-violation requirement on compliant calls.

## Entry 8: AI Authorship Disclosure for `R1`, `R4`, and `I1`–`I3` (`src/rules/r1_disclosure_order.py`, `src/rules/r4_third_party_leak.py`, `tests/invariants/test_invariants_1_to_3.py`)
- **What was asked:** Initially reserved `R1`, `R4`, and `I1`–`I3` for the candidate to implement, then explicitly instructed the AI (`"Write it for me"`) to implement them ahead of the deadline.
- **What went wrong / Attribution note:** No bug—transparency disclosure that `R1DisclosureOrderRule`, `R4ThirdPartyLeakRule`, and `test_i1_no_drops`/`test_i2_no_double_processing`/`test_i3_determinism` were written by Antigravity at the candidate's explicit request.
- **How it was fixed:** Documented here and updated `README.md` and `DEFENSE.md` so no documentation claims the candidate authored those files independently.

## Entry 9: `R1` Same-Segment `I6` Bug & Uncaught Mutation Gaps (`src/rules/r1_disclosure_order.py`, `tests/`)
- **What was asked:** Probe `I6` on a single low-confidence segment containing both `disclosure_recording` and `payment_discussion`, and run mutation checks on `R1` and `R4`.
- **What went wrong:** `R1DisclosureOrderRule.evaluate` had an unconditional `continue` after `matches_concept(seg, "disclosure_recording", ...)`, causing a low-confidence single segment with disclosure + payment to return `COMPLIANT` (`uncertain_indices=()`) standalone instead of `NEEDS_REVIEW` (masked only by `R2` when all 7 rules ran). Existing tests also missed an `R1` uncertain-disclosure bypass and an `R4` unprompted-borrower handoff bypass.
- **How it was found:** Caught by `I6` probe and mutation testing requested by the candidate and Claude review.
- **How it was fixed:** Moved `continue` inside the confident-disclosure `else:` branch (deduplicating `uncertain_disclosure_idx`), added 5 targeted unit/adversarial tests covering both gaps, and verified both former uncaught mutations fail the updated suite.

