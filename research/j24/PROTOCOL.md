# CARCUX-J24 protocol

A multi-source claim dataset from Bangladesh's July–August 2024 uprising, and a
pre-registered test of CARCUX's fusion on it. Version 0.1, frozen on 17 October 2026 at
the commit that adds this file; any later change is listed under *Changes* with its date
and reason, before the test set is looked at.

The feasibility check behind it is the document *CARCUX-J24 feasibility and protocol
v0.1* (17 October 2026).

## Ethics statement

**Purpose.** Research and education: a dataset for studying how reports about a crisis
agree, disagree and copy one another, and a test of methods that weigh sources by how
reliable they have been. Not journalism, not advocacy, and not a judgement of any
person, party or side.

**What is studied.** Claims about events (something happened, somewhere, at some time)
and what organisations published about them: newspapers, broadcasters, news agencies,
official bodies and fact-checkers. Their public reporting is the object of study, so
organisations are named.

**What is never collected or stored.**
- Names, photographs or contact details of victims, witnesses or any private individual.
  Claims are written without them ("a student", "a man").
- Social media handles. An account appears only as a salted hash, so the same account can
  be recognised without saying who it is.
- Copies of posts, articles, photos or videos. The dataset holds links, dates, short
  excerpts (at most 300 characters, with names replaced by [PERSON]) and labels.
- Any political attribute of anyone: no party, side, ideology or religion is recorded
  for a person or an outlet (CARCUX scope boundary). The country where an outlet is
  registered is recorded, as a fact, and used only in the pre-registered analysis H4,
  never by a model.

**Truth is not ours to decide.** Whether a claim is true comes only from independent
professional sources: the UN human rights office's fact-finding report and the published
verdicts of recognised fact-checking organisations. Nobody on this project labels a claim
true or false. Annotators label only what each report says about a claim (its stance).

**Even-handedness.** Claims enter the dataset through two fixed rules (every claim checked
by the listed fact-checkers in the window; every incident the UN report finds), not by
choice. Claims about every side and every period, including violence after 5 August 2024,
are included as the fact-checkers and the UN found them. Whether Bangladeshi or foreign
outlets were more accurate is tested in both directions; no outlet is assumed reliable or
unreliable.

**Harm.** Social media links, which can lead to private individuals, are kept in a
separate restricted folder and are never published; researchers may request them under a
data-use agreement. Annotators use pseudonyms, are warned that material describes deaths
and violence, may skip any item and are never required to watch videos. Anyone may ask for
an item to be removed (takedown address in the dataset card).

**Collection.** Only public pages, through public interfaces, at one request every two
seconds or slower, honouring robots.txt, with an identifying user agent. Fact-check
articles and news pages are read, not republished.

**Approval.** The supervisor is informed of the project. Journals ask for an ethics
statement; this section is it, and a statement from the university's ethics committee
(approval or exemption) is added here before submission.

## Window

1 July – 15 August 2024 (the period of the OHCHR report).

## Sampling frames

1. **Fact-check frame:** every fact-check published in the window by Rumor Scanner,
   Dismislab, FactWatch, BD FactCheck (indexed automatically, `carcux_data.j24`),
   AFP Fact Check Bangla and BOOM Bangladesh (indexed by hand), about an event of the
   uprising or its aftermath.
2. **Incident frame:** every incident the OHCHR report finds on reasonable grounds,
   restated as claims. Coding: incidents only (violence, arson, shutdowns, curfews, arrests,
   public official actions and statements), not the report's findings on orders or
   responsibility; no names of victims or private people; no party, side or religion of any
   person; individual accounts of sexual violence and torture left out (no date or place to
   match, and restating them adds harm). A claim the report finds true or false is tier A; a
   claim it cannot confirm is unresolved; a figure or allegation it only passes on from
   another source (police, ministry, media) is kept for matching but is not ground truth.
   Claims are drafted from the report's text, each with its paragraph, page and a verbatim
   excerpt checked by program, and every one is checked by a person before use.

Fact-checkers are ground truth, so they are never also sources in the model.

## Items: what outlets published

Fact-checks cite few outlets each (median 1 in the pilot), so the reports about each claim
are collected from the outlets themselves:

- **Outlets:** every outlet cited by 3 or more fact-checks in the pilot index, plus BBC
  (English and Bangla), Al Jazeera, Reuters, AP, AFP, DW, The Guardian and The New York
  Times. The list is fixed in `carcux_data/j24/news_outlets.csv` before collection.
- **As published at the time:** articles are listed from the outlets' own sitemaps (or,
  for an outlet without usable sitemaps, the Internet Archive's index), and each is read
  from the Internet Archive (Wayback Machine) copy captured nearest to its published date,
  so later edits and deletions do not change what an outlet is recorded as having said. The
  capture time is stored with the item; a copy captured more than 30 days after the window
  is flagged, and an article with no copy in the archive is counted, not read live.
- **Stored:** link, outlet, capture time, published time when the page states it, title
  and an excerpt of at most 300 characters. Full text stays only in the collector's local
  cache, used to suggest which claims an article is about, and is never published.
- **Matching and stance:** the collector suggests article–claim pairs (place, date, topic
  words); people decide whether each pair is about the claim and label its stance. Nothing
  is labelled automatically.
- Gaps are reported, not filled: the internet shutdown (18–23 July) and outlets with few
  captures will have fewer items.

## Units and labels

- **Claim** (dataset `event`): one neutral, checkable statement: what, where, when.
  Types: occurrence, count, attribution, media authenticity, official action. Event types
  are schema v1.3's `civil_unrest` and `information` families.
- **Item** (dataset `observation`): one report about a claim by one source, with time and
  language. **Stance** (dataset `relation`): supports, partially supports, contradicts,
  related, unrelated; two annotators, blind to each other and to the verdict; Cohen's κ;
  "partially supports" means the item says the event happened but states a detail
  (number, place, date, cause) differently from the claim (not from the ground truth, which
  annotators do not see), as in the one-page annotator instructions v1.0;
  disagreements adjudicated. **Copies** (dataset `dependence`) as in CARCUX-BD.
- **Ground truth tiers:** A, a finding of the OHCHR report; B, a fact-check resting on
  primary evidence; C, two or more fact-checkers agreeing on secondary evidence.
  Unresolved claims are kept and excluded from veracity scores.

## Pilot (go / no-go)

1. Index the fact-checks (`python -m carcux_data.j24 index`).
2. Count recurring sources (`recurrence`).
3. Restate claims and confirm verdicts in the claim sheet (`claim-sheet`, `check-sheet`).
4. Restate the OHCHR incidents as claims.
5. Stance pilot: 50 items, two annotators.

Go if: at least 250 resolved claims; at least 25 % true after adding the incident frame;
at least 20 sources each on 5 or more claims. Otherwise the indexed fact-checks become a
smaller supplementary test in Paper 1.

## Evaluation (pre-registered)

- **Split:** claims grouped by incident; 70 / 30 by group, stratified by frame and phase;
  the test set drawn once with a seed fixed in this file before drawing, sealed, used once.
  Secondary: temporal (train July, test August).
- **Methods:** majority vote, TruthFinder, B7 social sensing (variants), a language-model
  judge, CARCUX `reliability-dep`; as implemented in `ai/fusion` at the frozen commit.
- **Metrics:** Brier score (primary), ECE, AUROC, share of false claims marked verified at
  80 %; paired bootstrap; results by frame and overall, calibration checked within frame.
- **Fact-checker robustness:** about two-thirds of the pilot's fact-checks are Rumor
  Scanner's, so results are also reported by fact-checker, and the primary analysis is
  repeated without Rumor Scanner's claims. Claims checked by more than one fact-checker
  report their agreement; a disagreement makes the claim unresolved.
- **H1** (descriptive): sources recur across claims.
- **H2** (primary): on the test set, `reliability-dep` has a lower Brier score than B7 and
  majority vote.
- **H3** (exploratory): source reliability differs between phases (to 18 July; the
  shutdown, 18–23 July; 24 July–4 August; after 5 August). Direction not assumed.
- **H4** (exploratory): reliability differs between outlets registered in Bangladesh and
  elsewhere. Either direction, or none, is reported as found.

Split seed: to be fixed here before the split is drawn.

## Running the pilot on Windows (Docker)

From `D:\CARCUX` in PowerShell. The output goes to `D:\CARCUX-J24`, outside the
repository, so nothing collected can be committed by mistake.

```powershell
# Once: make a private salt for hashing social media links and save it to a file.
# It is never printed. Keep the file (back it up); never paste its contents anywhere.
([guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")) |
  Set-Content -NoNewline D:\CARCUX-J24-salt.txt

# Each run (the repository is mounted read-only; output goes to D:\CARCUX-J24):
$env:CARCUX_J24_SALT = Get-Content -Raw D:\CARCUX-J24-salt.txt
docker run --rm -e PYTHONUNBUFFERED=1 -v "${PWD}:/repo:ro" -v "D:\CARCUX-J24:/out" -e CARCUX_J24_SALT `
  -e PYTHONPATH=/repo/data/tools -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim `
  sh -c "pip install -q --root-user-action=ignore jsonschema openpyxl && python -m carcux_data.j24 index --out /out && python -m carcux_data.j24 recurrence --out /out && python -m carcux_data.j24 claim-sheet --out /out"
```

### Claim sheet in batches (for a helper)

The claim sheet can be split into files of about 25 fact-checks, each with a bilingual
"Start here" page, a progress counter, clickable links and a `maybe_same_as` hint for rows
whose titles look like the same claim (a hint only; the person decides). Work already in
the sheet is carried over. The helper gets one batch at a time and enters a pseudonym in
`checked_by`. Whoever fills the claim sheet sees the fact-checkers' verdicts, so they are
not a stance annotator for J24.

```powershell
# Split D:\CARCUX-J24\claim_sheet.xlsx into D:\CARCUX-J24\batches\batch_01.xlsx, …
docker run --rm -v "${PWD}:/repo:ro" -v "D:\CARCUX-J24:/out" -e PYTHONPATH=/repo/data/tools `
  -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim `
  sh -c "pip install -q --root-user-action=ignore openpyxl && python -m carcux_data.j24 split-sheet --out /out --checked-by annotator-C"
# When the batches come back (saved into the same folder): join and check them
docker run --rm -v "${PWD}:/repo:ro" -v "D:\CARCUX-J24:/out" -e PYTHONPATH=/repo/data/tools `
  -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim `
  sh -c "pip install -q --root-user-action=ignore openpyxl && python -m carcux_data.j24 merge-sheets --out /out"
```

### News collection

Stage 1 lists each outlet's articles in the window from its sitemaps (outlets in
parallel). Stage 2 reads them from the archive, one request every 4 seconds, articles whose
title names the uprising first. A stopped run resumes where it stopped. An outlet whose
sitemaps give nothing can be listed with `news-list --from archive --outlets KEY` (slow).

```powershell
# Stage 1: list (all outlets)
docker run --rm -e PYTHONUNBUFFERED=1 -v "${PWD}:/repo:ro" -v "D:\CARCUX-J24:/out" -e PYTHONPATH=/repo/data/tools `
  -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim `
  sh -c "pip install -q --root-user-action=ignore jsonschema openpyxl && python -m carcux_data.j24 news-list --out /out"
# Stage 2, trial: one day, three outlets
docker run --rm -e PYTHONUNBUFFERED=1 -v "${PWD}:/repo:ro" -v "D:\CARCUX-J24:/out" -e PYTHONPATH=/repo/data/tools `
  -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim `
  sh -c "pip install -q --root-user-action=ignore jsonschema openpyxl && python -m carcux_data.j24 news-fetch --out /out --outlets prothomalo,thedailystar,bbc --since 2024-07-18 --until 2024-07-18"
```

The salt must be the same in every later run, or social links will hash differently. A
salt that has been shown in a chat or a screenshot is no longer private: make a new one
and index again.

### Paper 1: recount and simulations

`j24-recount` recomputes the counts the plan rests on (it reads no stance label). The
simulations use made-up claims only. They take about 26 processor-hours: some 4 to 6 hours
on a 6-core PC. Every finished dataset is saved, so a stopped run continues when the same
command is given again. Lower `--workers` to keep the PC usable meanwhile.

```powershell
# The counts (a few seconds).
docker run --rm -v "${PWD}:/repo:ro" -v "D:\CARCUX-J24:/out" -e PYTHONPATH=/repo/data/tools -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim python -m carcux_data.j24 j24-recount --out /out --claims /out/claims/CARCUX-J24_claims_v1.1.jsonl
# The simulations: first --quick (about 10 minutes), then without it.
docker run --rm -v "${PWD}:/repo:ro" -v "D:\CARCUX-J24:/out" -e PYTHONPATH=/repo/ai/fusion -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONUNBUFFERED=1 -e NUMBA_CACHE_DIR=/tmp/numba python:3.12-slim sh -c "pip install -q --root-user-action=ignore numpy scipy numba && python -m carcux_fusion.j24sim --out /out/sims --workers 10 --quick"
```

## Changes

- 1 January 2027, **Amendment 7: the value of a check is learned** (before the test below was run).

  *Cause of the losses in Amendment 6.* The planned gain was set against the real drop in log loss
  on held-out claims. It was too low for first checks (COVID-19: planned 0.074, real 0.130) and
  too high for later ones (Climate-FEVER: second check 0.213 and 0.130, third 0.132 and 0.068), so
  checks went to claims that were already settled. The guess in Amendment 6 was right in that the
  planner curve does not know when a claim is settled.

  *Repair* (`carcux_fusion.budget`). On training claims, held out from the planner curve in 3
  parts, up to 5 checks per claim are made and the real drop in log loss is regressed, with
  weights that cannot be negative, on the planned gain, on the doubt left in the verdict, and on
  both again for a first check. The next check goes to the highest learned value. The verdict
  curve, the same for every way, may now count the readings differently once something has been
  checked (two more numbers). Nothing is set by hand per data set.

  *Development data, no evidence.* AraStance, Emergent, Climate-FEVER and COVID-19 news. In a
  first version at 1 check per claim, log loss of ours / best rival of the five: 0.392 / 0.417,
  0.419 / 0.475, 0.238 / 0.259, 0.323 / 0.336. Final code, in the order of the tests:
  Climate-FEVER passed five of five, COVID-19 four (the fifth: -0.011, -0.027 to 0.007).

  *Confirmation 1e, Factcheck-Bench* (Wang et al. 2024; public repository). Claims taken from
  answers of a chatbot, judged true or false by people; five web texts for each with a human
  stance. Seen so far: the columns, the counts of single columns, and that every claim is found in
  one of the 94 answers. Never stance together with verdict. Complete or partial support is
  agree, refute disagree, irrelevant takes no side; claims without enough evidence are left out.
  Claims from the same answer are kept in one fold and resampled together. Two readers, 5 folds,
  4 repeats, 2,000 resamples, as before.

  *Tests*, the five of Amendment 6 in the same order, at 1 check per claim. Without a claim: 0.5
  and 2 checks, Brier, the plan without learning, the same number per claim with our choice, one
  answer in ten wrong. The method is not changed after the run, and the result is reported
  whatever it is.

  *Result (1 January 2027): all five tests passed.* 631 claims (472 true), 3,155 texts, 341
  copies, readers 57 and 61% right. Log loss of ours at 1 check per claim 0.429. Ours minus
  (1) random -0.068 (-0.097 to -0.042); (2) AI error, drawn -0.062 (-0.087 to -0.037); (3) claim
  doubt -0.056 (-0.094 to -0.020); (4) AI error -0.033 (-0.060 to -0.005); (5) the same number per
  claim where the readers differ -0.022 (-0.041 to -0.004). There was one run.

  *Beside the tests, and against us.* (a) At exactly 1 check per claim ours gave every claim one
  check, the same as "equal, ours": here the gain came from the choice of the article and not
  from sharing the budget. (b) Against the plan without learning the difference is not clear
  (-0.016, -0.041 to 0.008); the learning is shown to help on Climate-FEVER only (-0.050, -0.075
  to -0.024), which is development data. (c) With one answer in ten wrong, ours still beats random,
  AI error drawn and claim doubt, but no longer AI error (-0.006, -0.032 to 0.018) or the same
  number where the readers differ (+0.005, -0.020 to 0.032); at 2 checks the same number per claim
  with our choice is better (0.046, 0.017 to 0.077). (d) At 0.5 checks only random, AI error drawn
  and equal random are clearly beaten.

  *Development data, final code.* AraStance and Climate-FEVER five of five, COVID-19 four of five,
  Emergent (166 claims) one of five: ours has the lowest log loss there too, but the intervals are
  wide.

  *What may be said.* With answers that are right, at one check per claim, the method beats the
  ideas of the closest papers and the simple rules on a new data set. Not shown: that it holds for
  language models as readers, for news events such as J24, or when people often answer wrongly.

  *J24.* The learned value takes the place of the planned gain in the five secondary tests.

- 1 January 2027, **Amendment 6: one budget over all claims** (before the test below was run).

  *Why.* In Amendment 5 every claim got the same number of checks, and against the rule "check
  where the readers differ" the gain was shown on one data set only. But a check is wasted on a
  claim whose verdict is clear. The gain of Amendment 5 is in nats of the verdict, so gains of
  different claims can be compared, which the chance of an AI error cannot.

  *Method* (`carcux_fusion.budget`). One planner curve for any number of checks. The next check
  goes to the article with the largest gain in any claim. If the gains along each claim never
  rise, this is optimal under the planner for every budget and whatever the answers are: any way
  of spending B checks collects at most the B largest gains, and this one collects them.

  *Rivals*, all with the same verdict curve, fitted on training claims checked in the same way.
  Two are ideas of the closest papers moved to this task, not their full methods: **claim doubt**,
  the claim with the most uncertain verdict and in it an article where the readers differ (Nguyen
  et al., SIGMOD 2015 and VLDB 2019, choose the object or claim with the largest information gain,
  which for separate claims is the uncertainty of the claim); **AI error, drawn**, articles drawn
  with a chance that grows with the root of the expected reading error (Gligoric et al. 2024).
  Also AI error (the largest first), the same number for every claim (ours, where the readers
  differ, random), and random.

  *Development data, no evidence.* A first version at 1 check per claim: AraStance 0.400, claim
  doubt 0.430, AI error drawn 0.445, random 0.444, but the same number per claim with our choice
  0.393; Emergent 0.424, 0.468, 0.495, 0.503 and 0.472.

  *Confirmation 1d.* **Climate-FEVER** (Diggelmann et al. 2020): claims labelled supported or
  refuted, five evidence texts each. Only its columns and counts were seen. Its claim labels were
  derived from the labels of the evidence, so it tests the choice of checks and not whether stance
  tells the truth. Then **COVID-19 news** as in Amendment 5: its stances, verdicts and readings
  have been used, the shared budget has not. Two readers, 5 folds by groups of alike claims, 4
  repeats, 2,000 resamples of groups.

  *Tests*, log loss at 1 check per claim on average, for each data set in this order, each only if
  all before it passed: ours minus (1) random; (2) AI error, drawn; (3) claim doubt; (4) AI error;
  (5) the same number per claim where the readers differ. Without a claim: 0.5 and 2 checks,
  Brier, the same number per claim with our choice, claim doubt with our article, and a person who
  is wrong one time in ten. The method is not changed after the run.

  *Result (1 January 2027).* Log loss at 1 check per claim, ours minus the rival (95% interval):

  | Rival | COVID-19 news (832 claims) | Climate-FEVER (907 claims) |
  |---|---|---|
  | Random | -0.061 (-0.084 to -0.037) | -0.101 (-0.124 to -0.078) |
  | AI error, drawn | -0.061 (-0.085 to -0.035) | -0.085 (-0.108 to -0.061) |
  | Claim doubt | -0.026 (-0.047 to -0.005) | **+0.040 (0.016 to 0.063)** |
  | AI error | -0.068 (-0.092 to -0.041) | -0.046 (-0.063 to -0.031) |
  | Same number, readers differ | -0.006 (-0.025 to 0.013) | +0.013 (-0.013 to 0.040) |

  COVID-19 passed four of five, Climate-FEVER two of five: there claim doubt was better at 1 and
  2 checks, and so was the same number per claim with our choice at 1 check.

  *Beside the tests.* At half a check per claim ours had the lowest log loss of all nine ways in
  both sets; on COVID-19 it was better than each of the eight (claim doubt -0.027, -0.043 to
  -0.010), on Climate-FEVER than six, with the two claim-doubt rules level. On COVID-19, 0.5 checks
  per claim of ours (0.367) equal 2 random ones (0.367). With one answer in ten wrong ours still
  beat random and both AI-error rules at 1 check in both sets; its lead over claim doubt on
  COVID-19 was no longer clear (-0.017, -0.039 to 0.006).

  *Why Climate-FEVER differs is not known.* Rising gains are not the reason: the second gain is
  larger than the first in 6% of its claims and 8% in COVID-19. Its claim labels follow from the
  evidence labels by a rule, so a few checks settle a claim, which the smooth planner curve does
  not know; this is a guess. Both sets are development data from now on.

  *What may be said.* With a tight budget (half a check per claim) the gain in nats is the best or
  level with the best way to spend it. With one or more checks per claim it is clearly better than
  choosing by AI error, and no better than giving every claim the same number.

  *J24.* These five tests, with the language models' readings, take the place of tests 1 to 4 of
  Amendment 5 in the Holm-adjusted secondary family. Nothing else changes.

- 1 January 2027, **Amendment 5: which article to check** (before the test below was run).

  *Result of Amendment 4: failed.* 775 claims of AraStance and Emergent, readers 55 to 68% right.
  Without checks our model had log loss 0.550 against 0.474 for the curve, +0.076 (0.042 to
  0.110); with 2 checks +0.039 (-0.004 to 0.079). None of the four tests passed.

  *Why (looked at after the result).* The model takes a reader's slips to be the same for true
  and false claims. They are not: in AraStance the first reader sees support in 42% of the
  articles that support a true claim and in 13% of those that support a false one (0.66 and 0.64
  in Emergent). Letting the slips differ by verdict did not repair it: the model then counts
  every slip as separate evidence and is overconfident (calibration slope 0.68 and 0.44).
  **This touches C2 as well**, whose error model has the same assumption: P(reading | stance) by
  verdict is now a required check of C2 on real readings, before tau is interpreted; where it
  differs, C2 is reported with error tables by verdict as a sensitivity analysis.

  *New design* (`carcux_fusion.choose_check`). The verdict stays with a curve on shares; the
  algorithm chooses the checks. For each unchecked article it takes the likely answers, given
  both readings and any checked copy, and the verdict after each answer, and picks the article
  whose answer carries most information about the verdict (a weighted Jensen-Shannon
  divergence). The planner learns from randomly checked training claims; the final curve from
  training claims checked in the same way as the test claims. All ways of choosing use the same
  curve, so only the choice differs.

  *Development data, no evidence.* A first version had, with 1 check, log loss 0.399 against
  0.423 (readers differ) and 0.447 (random) on AraStance, and 0.462, 0.479 and 0.495 on Emergent.

  *Confirmation 1c, COVID-19 news.* The pages of Amendment 3, all stances kept, fact-checkers
  removed, 3 to 25 pages per claim. Stances and verdicts were used in Amendment 3; machine
  readings of them, and any choice of checks, are new. The two readers of Amendment 4 see the
  claim and the words of the page's URL, since the pages are not in the data set. Copies count
  only for URLs with more than 3 words. 5 folds by groups of alike claims, 4 repeats, 2,000
  resamples of groups.

  *Tests*, log loss, in this order, each only if all before it passed: (1) 1 check, ours minus
  random; (2) 2 checks, ours minus random; (3) 1 check, ours minus checks where the readers
  differ; (4) 2 checks, the same. The method is not changed after the run.

  *Result (1 January 2027): three of the four tests passed.* 832 claims (402 true), 7,055 pages,
  3,199 copies; readers 57 and 67% right. Log loss after 0, 1, 2, 3 checks: ours 0.453, 0.317,
  0.307, 0.298; readers differ 0.453, 0.338, 0.313, 0.302; random 0.453, 0.343, 0.319, 0.307.
  (1) -0.026 (-0.041 to -0.012); (2) -0.012 (-0.024 to -0.001); (3) -0.020 (-0.034 to -0.008);
  (4) -0.006 (-0.016 to 0.005), not passed.

  *A mistake, corrected.* In a first run the rule that only URLs with more than 3 words can show
  a copy was missing from the code, against the text above. That run passed test 1 alone: (1)
  -0.021 (-0.036 to -0.008), (2) -0.011 (-0.023 to 0.001), (3) -0.017 (-0.030 to -0.005). The
  code was brought in line with the text, nothing else was changed, and the run above is the
  registered one. Test 2 therefore rests on a thin margin.

  *Development data, final code.* Ours minus random, 1 check: AraStance -0.040 (-0.063 to
  -0.015), Emergent -0.030 (-0.071 to 0.008); 2 checks: -0.028 (-0.049 to -0.008) and -0.052
  (-0.100 to -0.007). Ours minus readers differ: no clear gain in either.

  *What may be said.* A chosen check is worth more than a random one. Against the simple rule
  "check where the readers differ" the gain is shown for the first check on one data set only.
  The readers are small text classifiers; language models are still to be tested.

  *J24.* Tests 1 to 4 with the language models' readings and the human stances as answers take
  the place of those of Amendment 4 in the Holm-adjusted secondary family. Nothing else changes.

- 1 January 2027, **Amendment 4: a verdict that knows its readers make mistakes, and the check
  that matters most** (before the test below was run). Confirmation 1b showed that no model
  does clearly better than a curve on the share of support when the stances are right. In CARCUX
  the stances are read by language models, and there the gap is large: on made-up claims the
  log loss with all parameters known is 0.40 to 0.50 with model readings and 0.26 to 0.48 with
  true stances. So the gain is sought in the readings, not in another formula.

  *The method* (`carcux_fusion.checked_lean`). One likelihood with three learned layers: the lean
  of the claim (Amendment 3), the stances with copies, and the readings of two models with the
  traps of C2. It gives the verdict from readings alone. With a budget of checks by a person it
  names, one at a time, the article whose true stance has the highest mutual information with
  the verdict, which is the expected drop in log loss. Developed on made-up claims only.

  *The test* (`carcux_fusion.reader_test`). Real articles, copies, human stances and verdicts of
  AraStance and Emergent. Their stances and verdicts are development data of earlier amendments;
  the machine readings are new. Two small readers (a linear model on words; boosted trees on
  overlap and topics) are trained on the stances of other claims, 10 folds by groups of alike
  claims, so their slips are real, though not those of the paper's language models. Claims with
  3 to 25 articles. The verdict models are trained in 5 folds on other groups. A check returns
  the human stance. The curve is trained on claims checked in the same way as the test claims.

  *Tests*, log loss with 2 checks unless said, both sets together, 2,000 resamples of groups,
  in this order, each only if all before it passed: (1) our model with our checks minus the
  curve with checks where the readers differ; (2) our checks minus random checks, our model;
  (3) our checks minus checks where the readers differ, our model; (4) without checks, our model
  minus the curve. Without a claim: each set alone, Brier, the curve with our checks, a richer
  curve, and our model without traps, links or lean. The method is not changed after the run.

  *J24.* Added as secondary tests in the Holm-adjusted family, with the language models'
  readings and the human stances as answers: tests 1 to 4. The primary test and C1 to C4 stay
  as registered; the gain of a check is part of C4's family of decisions, as a third action.

- 1 January 2027, **Amendment 3: the lean of a claim, and a third data set** (before the COVID-19
  data below are scored and before any human stance label of J24 is analysed). Confirmation 1
  left open whether the shared source is better than simpler repairs. Two causes were found on
  AraStance, Emergent and made-up claims, which are all development data now.

  *Cause 1.* Every model let an outlet's own rate lie as far as 1 (log odds) from the pooled
  one, and learned noise from outlets seen a few times: even on claims made by the model itself
  it lost to a two-number curve. The spread is now learned inside the training claims (3 inner
  folds; 0.1, 0.3, 0.6 or 1), for our models and for their rivals alike.

  *Cause 2.* The shared source is all or nothing. F5l (`carcux_fusion.claim_lean`) gives each
  claim a lean, normal with a learned spread sigma, that moves the chance of support of all its
  articles; story links stay as in F5. sigma = 0 is F5, sigma = phi = 0 the independent model.

  *Made-up claims, 12 sets per case, 440 training claims.* F5l is the best or within 0.004 log
  loss of the best in all five cases (independent, lean 1, lean 2, copying only, shared source),
  and recovers sigma (0.18, 0.98, 1.94 for 0, 1, 2).

  *Development data, no evidence.* Log loss of F5l / two-number curve / shared source /
  independent: AraStance 0.452 / 0.470 / 0.449 / 0.582; Emergent 0.341 / 0.309 / 0.350 / 0.525.
  So on Emergent the plain curve is ahead, not significantly; this is why it is now a rival.

  *Confirmation 1b, the COVID-19 rumor dataset* (Cheng et al., 2021; English; public
  repository). Seen so far: file structure, counts of single columns, and a few rows to read
  the format; never stance together with verdict. News part: claims labelled T or F (U is left
  out); each has a file of web pages with a human stance. "support" and its misspellings is
  agree, "deny" disagree, the rest takes no side; files without a stance header are read from
  the column after the website; files without a website column (found at the first start, which
  stopped while reading and scored no news claim) are left out. At the second start stories
  of hundreds of pages underflowed; the likelihood is now scaled, which changes no formula, and
  again no news score had been computed. Pages of fact-checkers (the list and the URL pattern in the
  code) are removed, since they state the verdict. Copies: 60% shared words in the URL's title.
  Claims that share 60% of their words are one group, kept in one fold and resampled together.
  5-fold cross-validation, one pass, seed 2024, 2,000 bootstrap resamples.

  *Tests.* Log loss of F5l minus, in this order: the independent model, F5, the independent
  model with its confidence corrected, the two-number curve on the share of support. Each
  counts only if the 95% interval is below zero and all before it passed. All four passed means
  the lean model is confirmed; fewer means the claim stops there. Beside them, without a claim:
  Brier, the shared source, no story links, claims with two or more articles, all pages
  including fact-checkers, and the part with tweets and replies. The model is not changed after
  this run; a failure is reported.

  *Result (1 January 2027): three of the four tests passed, the fourth did not.* 1,270 claims
  (536 true), 14,757 pages that take a side. Log loss of F5l 0.338. Minus the independent model
  (0.744) -0.406 (-0.583 to -0.248); minus F5 (0.699) -0.360 (-0.518 to -0.228); minus the
  independent model with its confidence corrected (0.412) -0.074 (-0.112 to -0.040); minus the
  two-number curve (0.323) +0.015 (-0.004 to 0.032), and on Brier the curve is better: +0.009
  (0.003 to 0.015). So the lean model is not confirmed as the best way to weigh articles.

  *Beside the tests.* With fact-checkers' pages kept (3,325 claims, where pages state the
  verdict) F5l was ahead of all four, and of the curve by -0.015 (-0.024 to -0.005). In the
  tweets (515 claims) replies said nothing about the verdict (AUC about 0.5): F5l, the curve and
  the corrected model fell back to the base rate (0.69), while the independent model (0.80), F5
  (0.78) and the shared source (0.72) were confidently wrong. Story links did not help: F5l without
  them was as good or better.

  *What the paper may say.* Adding up articles as independent evidence is overconfident in every
  news set tested (AraStance, Emergent, COVID-19), and correcting for it repairs that. The
  evidence lies in the share of articles on each side, not in their number, and a curve on that
  share is as good as our models. The paper does not claim a new best fusion model, nor that copy
  links improve verdicts. No further fusion model is developed on these data.

  *J24.* F5l takes the place of F5s in Confirmation 2, with the same four rivals in the
  Holm-adjusted secondary tests; F5s is reported beside it. The primary test does not change.

- 1 January 2027, **Amendment 2: a source shared by the whole claim** (before any human stance
  label of J24 is analysed, and before the Emergent data are seen). The AraStance preview
  below failed its main test and pointed to why: articles on one claim go wrong together even
  where their texts are not linked. The registered primary test of J24 does not change and is
  reported whatever it shows. This adds a model and its comparisons beside it.

  *Model (`carcux_fusion.shared_source`).* F5s adds a level above F5. Each claim has one hidden
  source with its own side. Every story, and every article that is alone, follows it with
  probability psi, else has its own origin; an article of a story keeps its origin's side with
  probability phi, else follows its outlet. psi = 0 is F5, and psi = phi = 0 the independent
  model, so nothing is assumed: both are learned from the training claims.

  *Checked on made-up claims.* 40 data sets per case, 440 training claims: with neither, one or
  both kinds of dependence, phi and psi are recovered within 0.1 (true psi 0.8, estimated
  0.79; true 0, at most 0.09); a weak psi of 0.3 is underestimated (0.18). Its mean log loss
  was never worse than that of the independent model or of F5 in any case.

  *AraStance is development data for this model*, since the idea came from it; its numbers are
  no evidence. There: log loss 0.446 against 0.532 (independent) and 0.499 (F5); without
  story links 0.443, so the links added nothing once the shared source was in.

  *Confirmation 1, Emergent* (Ferreira and Vlachos, 2016; English). Claims labelled true or
  false (unverified ones are left out); "for" is agree, "against" disagree, "observing" takes
  no side; one row per article, the last version if there are several; copies by the rules
  used for AraStance, on headlines and, where found, texts. Same cross-validation and
  bootstrap. Primary: log loss of F5s minus the independent model; it passes if the 95%
  interval is below zero. Log loss, because the fault being fixed is overconfidence; Brier is
  reported beside it. Secondary: F5s minus F5, and F5s with and without story links. If
  Emergent behaved like AraStance, 200 claims would pass 73% of the time and 300 nearly
  always (Brier only 8% and 22%).

  *Fixed before the run.* The file was found in a public research repository
  (thanhan/fc-aaai18). Only its columns and the counts of single columns were looked at, never
  stance together with verdict: 71 claims are true, 130 false, 139 unknown. The stance is
  `articleStance` (the whole article) in the article's last version; empty and "ignoring" take
  no side. Two further views, without a claim: the first version, and the headline's stance.
  The last version may have been written after the claim was settled; both models see the
  same articles, so this does not favour one, but it can make the claims look easier.

  *Result of Confirmation 1 (1 January 2027): the registered test passed.* 169 claims with an
  article that takes a side (62 true), 1,023 such articles, 668 of them copies. Log loss of
  F5s 0.330 against 0.519 for the independent model: -0.189 (-0.404 to -0.031). It also held
  in the two further views: -0.152 (-0.292 to -0.037) and -0.111 (-0.230 to -0.017).
  Not shown: Brier -0.010 (-0.025 to 0.002); F5s minus F5 -0.027 (-0.072 to 0.006); story
  links on top of the shared source +0.008 (-0.007 to 0.029). phi 0.56, psi 0.50.

  *Its limits, looked at after the result.* (1) The gain is carried by a few claims where the
  independent model was almost certain and wrong: without the three most helped claims it is
  -0.041, without the ten most helped +0.029 (taking out the best cases always lowers it, but
  the size matters). On 87% of the claims F5s is slightly worse. (2) A plain correction of the
  independent model's confidence (one slope and one shift, learned in training) reaches 0.360;
  F5s minus it is -0.030 (-0.083 to 0.024), so Emergent does not show that F5s is better than
  that; on AraStance, the development data, it was -0.041 (-0.066 to -0.019). (3) The verdicts
  of Emergent were given by journalists who read these same articles. So the claim is: counting
  dependent articles as independent makes a model overconfident, and modelling the dependence
  repairs this on a second data set. That the hidden source is the best way to do it is open.

  *Confirmation 2, J24.* Setting H, View B, the registered folds and bootstrap over events:
  F5s minus the independent model, F5s minus F5 and, added after Confirmation 1, F5s minus the
  tempered independent model, log loss, Brier beside it. They join the Holm-adjusted secondary
  tests. If F5 fails and F5s passes, the paper says that articles
  share sources beyond visible copying, and does not say that copy links helped.

- 1 January 2027, before any model is run on it: **a preview on AraStance**, while J24 is
  being labelled. AraStance (Alhindi et al., 2021; Arabic) has 910 claims, 4,063 claim-article
  pairs and one human stance per pair. It is another language, other events and one label per
  pair, so it is reported apart, never pooled with J24, and nothing for J24 is chosen or tuned
  on it. It has no licence we could find: it is used locally, not redistributed, and the
  authors are asked before it enters a paper.

  *Known weakness.* Every true claim comes from Reuters Arabic and every false one from three
  fact-checking sites, so the way claims were collected may give the verdict away. The claims'
  own four sites are removed from the articles (main view; all articles as a second view), and
  a method that sees only how many articles were found, and no stance, is reported beside the
  others. If it does as well as the stance methods, nothing about truth inference is claimed.

  *Model.* F5 for human stances: only articles that agree or disagree carry evidence; articles
  of one story share a hidden origin and keep its stance with probability phi, else follow
  their outlet's rate, which is shrunk to the pooled one; labels are wrong with probability
  0.05. Copies: J24's text rule (4-gram cosine at least 0.6 on the first 2,000 characters, or
  60% shared title words); the agency rule is left out, as its agencies are J24's. There are
  no publication dates, so no article is called the original.

  *Tests.* Claims with at least one side-taking article; 5-fold cross-validation, 10 repeats
  averaged, seed 2024; paired bootstrap over claims, 2,000 resamples. Primary: Brier score of
  the forest minus the same model with every article independent, main view, all claims; it
  passes if the 95% interval is below zero, and a gain under 0.01 is called small. Secondary,
  without a claim: the same in claims with a copy; against the share of support, with and
  without one vote per story; against links shuffled inside each claim (a control that should
  lose); and, in the news itself, how often an article sides against the verdict given that
  another of the same story, or of another story, does.

  *Language models (`read`, then `recur`).* Four local models in two families read every
  article of the claims with a related article, once, temperature 0. C3 on natural copies: D as
  defined below (same claim, same human stance), matched inside claims, bootstrap over claims,
  for the same model, another of its family, and the other family. A preview: one human label
  per pair and no check of the copy links, so it cannot confirm C3.

  *Power.* On made-up claims with far more copying than here, 400 claims gave intervals of
  about plus or minus 0.015 in Brier. With about one article in eight a copy, the primary test
  may well be inconclusive; that is then the result.

  *Seen before this entry:* the label counts, 513 copies by a rule close to the one above, and
  that articles joined by it share a stance in 88% of pairs against 69% of all related pairs.
  No verdict was compared with any stance.

  *Result, 1 January 2027 (rules pushed first, commit 0c7a1da).* 547 claims (263 true), 1,422
  side-taking articles, 393 of them copies. **The primary test does not pass:** Brier 0.1490
  against 0.1505, difference −0.0016 (95% interval −0.0080 to 0.0054); in the 215 claims with a
  copy, −0.0012 (−0.0191 to 0.0147). Shuffled links did as well as the detected ones (forest
  minus shuffled +0.0012, −0.0038 to 0.0062), so this preview gives no evidence that knowing
  which articles are copies helps. The stance methods clearly beat the one that sees only
  article numbers (forest minus it −0.0814, −0.1028 to −0.0581; AUC 0.835 against 0.669). In
  the news itself, given an article that sides against the verdict, another of the same story
  does so too in 97% of pairs and one of another story in 83% (difference 0.14, 0.05 to 0.23).

  *Exploratory, after seeing this.* Treating all articles of a claim as sharing one source gave
  log loss 0.442 against 0.532 for independent articles (difference −0.090, −0.144 to −0.039)
  and Brier 0.1431 (−0.0074, −0.0161 to 0.0005). Articles on one claim go wrong together far
  beyond detected copying. This was chosen after the results and needs a test on other data; a
  claim-wide shared source is a candidate comparison for J24, to be registered before any
  human stance label is analysed.

- 29 December 2026, before any human stance label is analysed, before any of the methods
  below is run on J24, and before the simulations below are run at full size: **the plan
  for Paper 1** (Technical Specification v1.3 and its Amendment 1). It adds to this
  protocol; hypothesis H2 is still reported as registered.

  *The data, by count.* 397 claim rows in scope form 323 claim groups; each group has 10
  candidate articles, so 3,230 pairs. 311 groups have a truth label (3,110 pairs); the
  other 12 (120 pairs) have no usable or no consistent published verdict and are used
  for stance and copying only. The 311 are one set, divided: 218 training and 93 holdout
  groups; the 218 are divided into 40 C3 pilot and 178 C3 main-test groups.
  `j24-recount` checks every one of these numbers.

  *What OHCHR is here.* A source of truth labels inside J24, not a second dataset. All
  89 TRUE groups and 7 of the 222 FALSE groups rest on its report of 12 February 2025,
  which gives official findings, not independent ground truth for every claim; the other
  FALSE groups rest on published fact-checks. It therefore cannot serve as an external
  benchmark: nearly all its groups are TRUE, and it is part of the training labels. The
  agent may never open the report. Transfer is tested on the label-origin-diverse set
  (View C of v1.3) and on the public crowdsourcing benchmarks (`fuse-bench`), reported
  apart and never pooled with J24.

  *Primary analysis (unchanged since v1.3).* F5 (provenance forest, stance inheritance,
  hidden origins) against the same model with every article treated as independent.
  Human stance labels with a volunteer error model; articles that report a fact-check of
  the claim removed; Brier score; 5-fold cross-validation inside the training claim
  groups; paired bootstrap over events, 2,000 resamples, seed 2024. It succeeds if the
  95% interval lies below zero. Key secondary, tested only if the primary succeeds: the
  shared-LLM-error model against the same model with independent LLM errors, on LLM
  labels. Other comparisons are Holm-adjusted. A gain under 0.01 is called small
  whatever its interval. The holdout, whose automatic-stance results were seen once on
  30 October 2026, is run once at the end. "Error" means error against the published
  verdict, never against unquestionable truth.

  *C3, does a misreading return on another version?* R is a model's stance for an
  original, R' for a version of it, R° for an unrelated article on the same claim; all
  three have the same human stance z, model, prompt and settings. Primary: D = P(R' = R
  | R ≠ z) − P(R° = R | R ≠ z), for paraphrase, machine translation and human-verified
  translation; 300 originals, at most two per claim (122 of the 178 claims give two, 56
  give one), 4 models in 2 families, claim-clustered intervals, Holm over the three.
  Dependence is claimed if the stance alpha is at least 0.667, every half-width is at
  most 0.08, and at least one type passes with D above zero in both families. "No
  dependence" is claimed only if the upper limit is below 0.10 for all three. Secondary:
  E = P(R' ≠ z | R = z), a version that is misread although the original was read
  correctly; and the same excess for another model of the same family and of the other
  family, which separates model-specific from family-wide errors. Descriptive only: W =
  P(R' ≠ z and R' ≠ R | R ≠ z), misread again but differently. D is about the same wrong
  stance returning, not about errors in general, and is always described that way. Two
  people label each stance and a third settles disagreements; D is also reported without
  the disputed items. Edited copies (one new fact) are a stress test outside D; exact
  copies only check the pipeline. 40 pilot claim groups (`j24-recount`, seed 2024,
  training groups only) never enter the main test.

  *C2, cross-version error dependence.* Two traps: content (shared by all models reading
  an article) and model (one model's own). A version keeps its parent's trap with
  probability tau_C (by relation and language) or tau_M (by relation and family),
  partially pooled. A link may itself be wrong, so each counts only with the probability
  that it is real. Each reading has one cause, the content trap first, so nothing is
  counted twice. A trap is a pull toward one label; if that label happens to be the true
  one it does no harm, so traps are not restricted to wrong labels. Ladder: F6a (no
  dependence, v1.3), F6b (content), F6c (content and model); all are fitted and
  reported. Gains are also reported for groups with three or more copies, translated
  groups, and groups with uncertain ancestry.

  *C1, audit of the error split.* Four worlds (predicted or human-verified stances,
  predicted or human-verified links) give stance, link, interaction and total shares. 60
  claim groups are drawn with probability proportional to the root of the weighted
  simulated variance of the four targets, mixed with 25% equal probability; fixed-size
  conditional Poisson sampling, exact joint probabilities, Sen–Yates–Grundy variance,
  the larger of it and the model's variance, and a t interval with effective degrees of
  freedom (`carcux_fusion.j24sim.audit`). This replaces equal probabilities within
  strata. Ancestry is coded as one parent, several, a shared outside origin, none, or
  cannot tell. The share of "cannot tell" is reported first, with the link share if
  those were best or worst. The interaction says only that the two repairs do not add up
  on this loss; it is never read as one kind of error causing the other.

  *C4, a new article or a new reading?* Actions: open a new article (1), or have a held
  article read by a **different model**, the least-used family first (0.25; also 0.1 and
  0.5). The same model is never asked twice. Wrong decision 1, abstain 0.2 (also 0.1 and
  0.3), 0.002 per unit of cost. A different model is not assumed to be independent:
  shared traps are part of the belief. The policy is a rollout over the best tuned fixed
  rule; the tuned rules include reading two or three articles first and having the other
  family check them, always using the least-used family. Risk removed per unit of cost
  is reported. It succeeds if, with the belief held equal, both actions beat new
  articles alone with a 95% interval below zero, and the agent beats the tuned fixed
  rule.

  *Simulations, fixed now (`carcux_fusion.j24sim`).* Made-up claims only. Rules: (1) C2
  with nothing known in advance: if, in scenarios A to E (each trap absent or present,
  ancestry quality high or moderate), both tau have a mean error of at most 0.10 and 95%
  intervals that cover at least 90% of the time, F6c is C2's model; if only tau_C does,
  F6b is and F6c is exploratory; if neither, dependence is reported only on
  human-verified links. 120 datasets each. Ten harder cases (ancestry poor, 60% of links
  missing, traps shared within a family, two models of two families or of one, six
  models, both traps pulling to one wrong label, only one kind of trap with one label,
  rare traps) are not in the rule: with bias, RMSE, coverage and the correlation of the
  two estimates they show where separation breaks, and C2 is not claimed for a case that
  fails the same limits. (2) C3's full rule should pass at least 80% of the time at tau
  = 0.3; if not, the smallest tau that reaches 80% is stated. (3) C4's policy effect is
  claimed only for the settings where its interval is below zero; required: the base
  case, abstaining at 0.1 and 0.3, and a wrong belief. (4) C1's interval must cover the
  human-verified target at least 93% of the time in scenarios A to F and with a wrong
  fusion model; if not, the interval is widened and checked on new seeds before use on
  J24. A stress case with very unequal sampling chances is reported beside them. (5) All
  four together, scenarios A to F (content, model and ancestry quality), with every part
  removed in turn, is reported in full whatever it shows. A failed rule is reported, not
  repaired by changing the rule. Loss is scored as its expectation given everything read
  under the simulation's real parameters, which removes the noise of single outcomes. In
  these runs two models read each article in C1, C4 and the joint run (four in C2 and
  C3), relation types and languages share one tau, and the link detector's error rates
  are taken as known.

  *What was seen before this entry.* Smaller simulations, listed in the Novelty Plan
  version 3 (known parameters; content trap only for C1 and C4), and runs of this code
  with two datasets per scenario to check that it works, and two more of each harder C2
  case. Those checks showed two faults, fixed before the full run: a prior that kept tau
  away from zero, and false links that pulled tau down because their uncertainty was
  ignored. The code and texts were drafted with an AI assistant (Claude) under
  annotator-A's direction and are reviewed by annotator-A.

- 7 November 2026, after the first `fuse-sim` run (whose means are known) and before this
  paired analysis: `fuse-sim` also reports paired comparisons over the seeds, since every
  method sees the same simulated stances in a seed. Two comparisons are fixed now:
  CARCUX with text copies against reliability (the best baseline), and against CARCUX with
  no copy discount (what the discount adds), each on AUC, Brier and ECE, in both scenarios
  (12 tests). For each: wins out of the seeds, the mean paired difference, and a two-sided
  exact Wilcoxon signed-rank p-value, Holm-corrected over the 12. The run is the same
  (same seeds); it is still a simulation preview, not a result, and the comparisons were
  chosen after seeing the means, which the report states.
- 7 November 2026, before it is run: a semi-synthetic preview of the fusion results
  (`fuse-sim`). It keeps J24's real structure (the training claim groups and their truth,
  the outlets of each claim's candidate articles, and the text-copy stories) and replaces
  the stances by simulated ones: each outlet gets an accuracy (most 0.65–0.90, three
  "amplifier" outlets 0.35–0.50, drawn per seed), each story's origin article takes a stance
  with probability 0.5 (repeats or corrects, 15% of firm stances softened to questions),
  correct with the outlet's accuracy, and every copy repeats its origin's stance. The four
  methods and CARCUX with title or text copies are scored by 5-fold cross-validation on the
  training claims only, 20 seeds, reporting mean AUC, Brier and ECE with their spread, and
  also with copies made independent, to show what copying does. It is a simulation under
  stated assumptions: it previews behaviour on J24's sparsity and copying and is not a
  result; nothing is tuned on it, and the test split is not read.

- 2 November 2026, before any stance label is seen and before the detector below is run
  on J24: copies from article text. The title rule (60% shared title words) finds only 1.7%
  of the candidate articles to be copies, which is implausibly low for outlets that rewrite
  agency reports. `j24-copies` compares the text of the articles of each claim (first 2,000
  characters, character 4-gram cosine): two articles are one story if the cosine is at least
  0.6 (the platform detector's default, not tuned here), or if both credit the same news
  agency (BSS, UNB, AFP, Reuters, AP, PTI, IANS, ANI) and the cosine is at least 0.3, or if
  the title rule joins them. It writes a check sheet: 60 pairs it calls copies and 60 near
  misses (cosine 0.35–0.6), drawn with seed 2024, to be judged by a person (same story or
  not) without seeing the detector's reason; precision and the share of near misses that
  are copies are reported. Whether fusion uses text copies instead of title copies on the
  J24 test is decided by `fuse-cv` on the training claims only, with human stances, before
  the test split is used.

- 2 November 2026, result of the calibration step above: **not adopted**. The first
  Platt fit diverged when training scores separated the classes (a ≈ 10^5 on Duck); it was
  fixed (ridge towards the identity, damped Newton, a in [0.05, 3], b in [-5, 5]) before
  the results below, all on the development datasets. Mean ECE at 1 and 2 answers per item,
  CARCUX → carcux_cal: Sentiment 0.042 → 0.036, Product 0.012 → 0.011, Duck 0.112 → 0.121.
  AUC was unchanged on Sentiment and Product but fell on Duck at 1 answer (0.668 → 0.644),
  beyond the 0.005 allowed, so the rule is not met. The empirical-Bayes variant was also
  checked at 1–3 answers on the development datasets and did not help either. CARCUX stays
  as it is; its calibration at scarce votes is already good on Product (ECE 0.016 at one
  answer) and Sentiment (0.049). Neither variant is run on a fresh dataset.

- 2 November 2026, before any run of the change below: calibration for scarce votes.
  `carcux_cal` is CARCUX followed by Platt scaling (P = sigmoid(a·logit(p) + b)), with a and
  b fitted on out-of-fold scores inside the training items only (3-fold), so the method
  learns how far to soften its own confidence. Development datasets: Product, Duck and
  Sentiment, with each item's answers cut to 1, 2, 3 and all (3 seeds). Adopted only if, at
  1 and 2 answers per item, mean ECE falls on at least two of the three datasets and AUC
  drops by no more than 0.005 on any. If adopted, it is tested once on a dataset not yet
  used in this project and then on the J24 human-stance test; RTE, TEMP, Mozafari and
  Relevance are not used to judge it. If not adopted, that is reported.

- 2 November 2026, before any method is run on these data: a diagnostic of how the
  methods behave as votes get scarce, on two datasets never used in this project: RTE and
  TEMP (Snow, O'Connor, Jurafsky & Ng, EMNLP 2008; 800 and 462 items, 10 answers each). Each
  item's answers are randomly cut to 1, 2, 3 and 5 (and all 10), 3 seeds, and the four
  methods, unchanged, are scored by 5-fold cross-validation on AUC, calibration (ECE) and
  accuracy on the 80% most confident items. Nothing is tuned on these runs; they describe
  where the methods break. A later calibration step is not to be judged on them.

- 2 November 2026, result of the sparse-vote work above: on the development datasets
  `carcux_eb` gave no gain (AUC Product 0.905 vs 0.906, Sentiment 0.990 vs 0.991, Duck
  0.951 vs 0.952; ECE equal within 0.002), so it is **not adopted** and was not run on the
  held-out datasets. CARCUX is unchanged. The new trust measures were then computed for the
  unchanged methods on all datasets. CARCUX is the best calibrated method on Product (ECE
  0.013) and Sentiment (0.028), but on the noisier held-out sets every learned method is
  overconfident (ECE on Mozafari: CARCUX 0.152, majority 0.147; on Relevance: CARCUX 0.114,
  majority 0.040). Because this was seen on the held-out sets, any calibration step
  developed from it must be judged on data not yet used: the J24 human-stance test and any
  new benchmark, not Mozafari or Relevance.

- 2 November 2026, before the change below is run on any held-out dataset: work on
  sparse votes (few votes per source and per claim). Proposed change: `carcux_eb`, which
  replaces the fixed Beta prior on each source's two rates by an empirical-Bayes prior
  centred on the pooled rates of all sources (re-estimated in every EM step), with its
  strength chosen by 3-fold cross-validation inside the training items, so that a source
  with few votes is pulled towards how sources behave on average rather than towards a
  fixed guess. Trustworthiness is measured as well as ranking: expected calibration error
  (10 equal-count bins) and accuracy on the 80% most confident items. Development datasets
  (the change may be revised on them): Product, Duck, Sentiment. Held-out datasets (run once
  after the change is frozen, every number reported): Mozafari, Relevance (binarised), HIT
  spam. The baseline methods' results on the held-out sets were already seen on
  1–2 November; the new variant's were not. The J24 test split stays sealed.

- 1 November 2026, after `fuse-cv` on the training claims with automatic stances and
  before any stance label or test result: (1) majority vote and unsupervised Dawid-Skene
  scored below chance (AUC 0.37 and 0.35), so with automatic stances supporting votes are
  more common on false claims; the learned methods recover the sign (reliability 0.68,
  CARCUX 0.61). The copy discount (+0.015 AUC) and stance confidence (+0.03) helped,
  question votes made no difference, and the Beta(2,1) prior on outlet rates hurt (flat
  prior 0.66). The prior is therefore no longer fixed: `fuse` chooses Beta(2,1) or
  Beta(1,1) by 5-fold cross-validation inside the training claims (ties keep Beta(2,1)),
  and the choice is reported. (2) Dawid-Skene now learns the share of true claims, as in
  the original method, so the baseline is not handicapped by the imbalance. (3) Every
  claim group's truth is confounded with its source: all 89 true groups come from the
  OHCHR report and every fact-checked group is false. Reports therefore include a
  reference that sees no vote, the claim's source alone, and results are discussed as
  what outlet coverage adds; Paper 1 reports this limitation and uses the crowdsourcing
  benchmarks as a check free of it.

- 1 November 2026, before any stance label is seen and without reading the test claims:
  fusion development tools (`fuse-cv`, `fuse-bench`). `fuse-cv` runs 5-fold
  cross-validation (seed 2024) inside the training claim groups only, the test split being
  removed before anything is loaded, with ablations of CARCUX (no copy discount, no stance
  confidence, a flat Beta(1,1) prior, question votes dropped). `fuse-bench` runs the same
  methods on public crowdsourcing truth-inference datasets (Zheng et al., PVLDB 2017), where
  workers stand in for outlets, as an external check that the methods behave as expected
  when sources recur. Any change made from these results is recorded here before the test
  split is used. The AUC is now computed from ranks (same value, faster).

- 1 November 2026, before any stance label is seen: (1) the public release (`j24-release`)
  holds links, archive links, metadata, claims and labels but no article text and no
  excerpts, because the outlets hold the copyright and names in excerpts cannot yet be
  replaced reliably in Bangla; `j24-fulltext` rebuilds the text from the archive copies.
  Evidence text in the claims is cut to 300 characters with social-media links and handles
  removed, and the release is refused if a privacy check finds text, notes or handles.
  (2) Results are reported with 95% percentile bootstrap intervals (2,000 resamples, seed
  2024): over shared pairs for Krippendorff's alpha, over test pairs for stance macro-F1,
  and over test claims for fusion AUC and Brier, with CARCUX's AUC gain over each other
  method computed on the same resamples (paired).

- 30 October 2026, the fusion experiment for Paper 1 (`fuse`). Truth per claim group:
  OHCHR found = true, contradicted = false; fact-check true = true; false, altered or
  misleading = false; relayed, unproven, partly-true and groups with conflicting verdicts
  have none. Stances become votes (repeats +1, corrects −1, questions −0.5; mentions and
  unrelated none); articles of one claim whose titles share at least 60% of their words
  count as one story and share one vote. Methods: smoothed majority; supervised outlet
  reliability; unsupervised Dawid-Skene EM; and the proposed CARCUX fusion (Dawid-Skene EM
  with separate per-outlet rates for supporting true and opposing false claims under
  Beta(2,1) priors, training claims clamped to their truth, votes weighted by stance
  confidence and the copy discount, prior = training base rate). Split: 30% of the
  claim groups with truth as test (seed 2024), the rest for training; metrics AUC,
  accuracy, macro-F1 and Brier, on all test claims and on those with at least one vote.
  Disclosure: while building it, one run with the automatic stances (provisional default
  thresholds, before any human label) was looked at on the test split (AUC: majority
  0.38, reliability 0.63, Dawid-Skene 0.37, CARCUX 0.56; 91 test claims with votes).
  The methods are frozen as committed here; from now on any development uses
  cross-validation within the training claims only, and the test split is used once for
  the reported results with the human stances.

- 29 October 2026, before any stance label is seen: (1) the reader no longer takes text
  from headline lists, tabs, sidebars and the title or intro paragraphs of side cards
  (classes such as related, most-read, type-counter, tabs-panel; broad words like card or
  widget are not used because some outlets wrap the article in them). The Daily Star's
  pages carried its "most read" headlines and a side-card sentence into every article;
  the other outlets' samples read exactly as before. The candidate pairs already in
  labelling are kept as they are; only the texts and the automatic stance features are
  made again. `claims-match` now refuses to overwrite candidates without `--force`.
  (2) Having looked at the stance features (not at any label): the inference model often
  rates unrelated or number-differing sentences as contradiction, so the decision rule
  gains a cue-only path (many correction words give corrects) and the similarity grid is
  finer within the range the embeddings actually take (0.78–0.88). Both are chosen on the
  development split only, as fixed above.

- 29 October 2026, while the stance sheets are being labelled and before any label is
  seen: the stance labelling and its evaluation are fixed. Three labellers (pseudonyms
  given by annotator-A; none has seen the fact-check verdicts) each label one third of
  the 3,230 candidate pairs with five labels (repeats, questions, corrects, mentions,
  unrelated) following a Bangla guide; each claim is shown in English and in an AI
  (Claude) Bangla translation, the English being authoritative. 45 pairs (15 from each
  part) are labelled by all three; agreement is Krippendorff's alpha (nominal) on them.
  Gold labels: the single label of a pair, or the majority on shared pairs; a tie has no
  gold label. 9 pairs labelled by Claude as worked examples are excluded. The automatic
  baseline (`stance-auto`) uses multilingual-e5-small to pick the 3 article sentences
  closest to the claim (from the title and the 8 sentences sharing most words) and
  mDeBERTa-v3-base-xnli-multilingual-nli-2mil7 for entailment and contradiction, with
  cue-word counts for correction and doubt; the claim is given in the article's
  language. Its five thresholds are chosen by grid search (macro-F1) on a development
  split of 20% of the claim groups (seed 2024) and reported once on the other 80%,
  against a majority-class and a similarity-only baseline (`stance-eval`).

- 29 October 2026, after looking at the candidates made with `--embed` and before any is
  labelled: the multilingual model kept the candidate quality but did not bring Bangla
  articles to the English OHCHR claims (3% Bangla), and one outlet (The Daily Star) made
  up half of all candidates. The candidate list per claim is therefore balanced: at most
  3 articles from one outlet, and 5 Bangla and 5 English articles while both languages
  have candidates (the rest filled from either), each chosen in rank order. This sets
  how the labelled sample is drawn, not how articles are scored; it was fixed before any
  pair was labelled.

- 28 October 2026, after looking at a sample of the first candidates and before any is
  labelled: a story saved under two addresses was listed more than once for a claim, so
  candidates are now kept once per outlet and title. The English OHCHR claims found
  mostly English articles (BM25 cannot cross languages), so the candidates are made with
  `--embed` (the multilingual model, as described above), not BM25 alone. No candidate
  had been labelled; nothing was tuned on labels.

- 28 October 2026, before any article is labelled and before any result: the matcher.
  `news-texts` writes the text of every collected article that is an article, has at
  least 300 characters of text and was published in the window (or has no known date),
  from the saved pages. `claims-match` then ranks candidate articles for each claim group
  of claims v1: articles dated from 7 days before to 21 days after the claim's date (its
  event date, else a week before the first fact-check), ranked by BM25 on words with a
  light Bangla suffix strip; the query joins the English claim with the fact-checkers' own
  Bangla titles and sentences, so Bangla articles are found without translation. With
  `--embed`, BM25 is fused (reciprocal rank fusion, k = 60) with the multilingual
  sentence model intfloat/multilingual-e5-small. The top 10 per group go to a candidate
  sheet for stance labelling (repeats, questions, corrects, mentions, unrelated). The
  sheet shows no verdicts; annotator-A has seen the verdicts and does not label stance.
  These settings (window, top 10, model) are fixed before labelling and not tuned on
  labelled pairs.

- 28 October 2026, before the matcher is built and before any result: the fact-check
  claim sheet is complete. All 459 fact-checks (Rumor Scanner, Dismislab, FactWatch,
  1 July–15 August 2024) were drafted by an AI assistant and checked row by row by
  annotator-A; 290 are about the uprising. Rules settled while checking: (1) the check
  says whether the draft is right, never whether the news is true; an annotator's own
  view of what happened is not recorded, and a row the annotator disagrees with is marked
  "disputed" with the fact-checker's verdict kept; (2) a fact-check that covers several
  claims at once (a roundup) is coded misleading as a whole, with one general claim;
  (3) a fact-check of a claim already in the sheet (another fact-checker, or an English
  version) points to it with same_claim_as and keeps its own fact-checker's verdict, so
  disagreements between fact-checkers stay visible; (4) satire is not a verdict, and a
  satire row is dropped; (5) a live-update page is not a fact-check and is dropped. A
  consistency pass (codes, links, dates, privacy) fixed two event codes and removed
  remaining names, religion and party labels attached to persons from the evidence text.
  Merged with the 107 OHCHR incident claims into claims v1: 397 rows in scope in 323
  claim groups, 96 of them ground truth (OHCHR found or contradicted). Because annotator-A
  marked nearly every draft as correct, a random sample of 100 fact-check rows (seed 2024)
  will be fully re-checked against the source and the draft error rate reported.

- 28 October 2026, before any article is matched to a claim and before any result: the
  article reader was fixed on 18 saved sample pages from six outlets. Dates are now read
  in the formats the outlets use (Bangla digits and month names, "29 June 2024", "2024-07-18
  10:05"), and a placeholder date (1970) or one without a day is rejected. When the page's
  own date field is missing or unusable, the date is taken, in this order, from the
  article's address (Kaler Kantho, Somoy), the line after "প্রকাশ:" or "Published:", a
  time stamp in the page's script data, and last the upload time in the lead image's file
  name (Jugantor prints no article date; this is an approximation). Each record says where
  its date came from (`published_source`), so the approximate ones can be left out of any
  analysis that depends on time. Ittefaq captures were saved still compressed and are now
  decompressed (its earlier "text" was unreadable bytes); Somoy's text is read from its Nuxt
  page state; Kaler Kantho's escaped JSON-LD body is cleaned. Section pages (for example
  /country-news) are marked `is_article: false`. Some Kaler Kantho captures are empty
  page shells and have no text to recover.

- 28 October 2026, before any claim from the fact-check frame is used and before any
  result: the claim sheet is drafted by an AI assistant from each fact-check's own text
  (exported from the local cache, `factcheck-export`) and every row is then verified by a
  human annotator against the fact-check (ok / fix / drop), as was done for the OHCHR
  incident claims. The verdict is the fact-checker's, copied from its article, never the
  assistant's or the annotator's own judgement. Drafted and verified rows are reported as
  such. Reason: the helper annotator could not take part.

- 28 October 2026, after collection and before any matching, stance label or result: the
  article reader also takes text from a page's JSON-LD article body, its script data, or
  its longer text blocks when the page has no paragraphs (BBC, Ittefaq and Kaler Kantho
  pages had yielded no text), and all collected pages are re-read offline from the cache
  with it (`news-rebuild`), joining the parallel runs and dropping duplicates. Articles are
  later kept for matching only if published in the window. Coverage notes: most Desh
  Rupantor articles listed by its sitemaps have no archive copy (about 7,000), and many
  Hindustan Times copies failed; both are reported per outlet.

- 24 October 2026, before any stance label or result: outlet address filters are matched
  against the decoded address (Bangla-script addresses are stored percent-encoded, so DW
  Bangla matched nothing), and DW Bangla is kept whole, as it reports mostly on Bangladesh.
  The Guardian's archive index refused access (HTTP 403) twice; it is a coverage gap.

- 18 October 2026, before any stance label or result: the archive index is read page by
  page (its paged interface, `news-list --from archive-pages`), because week-by-week prefix
  queries made the index search each section's whole history and time out (HTTP 503/504).
  Same index, same window and filters; procedure only.

- 18 October 2026, before any stance label or result: a probe of the 30 outlets without
  usable sitemaps found a working date-listing page for 1 (5 block automated requests with
  403, Reuters disallows robots, several build their pages with JavaScript, the rest use
  addresses the probe did not guess). GDELT's public article index, checked for 2 August
  2024, listed no articles for most Bangladeshi outlets and 10–19 % of the sitemap-listed
  articles of the two it did list, so it is not used. Missing outlets are listed from the
  Internet Archive's index (slow, unattended) in a fixed priority order; outlets still
  unlisted when collection closes are reported as coverage gaps.

- 18 October 2026, before any claim was used or any result: coding rules for the incident
  frame added (see Sampling frames), after reading the OHCHR report and before checking the
  draft claims.

- 18 October 2026, before any claim was restated: the claim sheet may be filled in batches
  by a second person (pseudonym in `checked_by`), with a tool hint for possible duplicates
  that the person confirms or ignores. Who filled each row is kept. The claim sheet's
  filler is excluded from stance annotation, since they have seen the verdicts. Procedure
  only.
- 18 October 2026, before any claim, stance or result: reading order uses the listed title,
  or a headline-like address, to read likely-uprising articles first; a first pass may skip
  articles whose title or address is clearly about something else (`--only-likely`), and a
  second pass reads them, or the number left unread is reported per outlet. Sitemaps listed
  12 of the 42 outlets; the rest are listed from the archive index, more slowly, and any
  outlet still unlisted is reported as a coverage gap.
- 18 October 2026, before any stance label: "partially supports" is judged against the
  claim's own details, so annotators stay blind to the verdict (CARCUX-BD judges it against
  ground truth, which J24 annotators must not see).
- 18 October 2026, before any claim, stance or result: articles are listed from outlets'
  sitemaps instead of the Internet Archive's index, which in the trial (three outlets)
  answered with repeated 503 and 504 errors over ten hours and left whole weeks unlisted;
  articles are still read from archive copies (1,306 read in the trial, none failed).
  Copies captured more than 30 days after the window are flagged. Procedure only.
- 17 October 2026, after the pilot index and before any claim, stance or result:
  added the item collection from outlets (Wayback captures, fixed outlet list) and the
  fact-checker robustness analyses, because the pilot found a median of one outlet per
  fact-check and two-thirds of fact-checks from one organisation.
- 17 October 2026: the Docker command runs the tool from the read-only source folder
  (no install into the repository, which Windows refused) and keeps the salt in a file.
  Procedure only; nothing in the design changed.
