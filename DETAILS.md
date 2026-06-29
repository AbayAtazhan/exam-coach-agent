# Pulse — In-Play Match Reasoning

## Research question

**Given a real match frozen at a chosen minute — with only the score and the events so far — can a model read the live situation (who is on top, what the key threats are) and correctly say what is likely to follow? And does its read update sensibly as the game evolves?**

This is the one thing the whole project tries to answer. Predicting a match before it starts is one thing; understanding it *while it is happening* is much harder. A live game is a moving target — the situation at minute 20 can look nothing like minute 70 — and the model only knows what has happened so far, not how it ends. The test is genuine situational understanding, not reciting final results.

## What the agent should do

The core of this project is an **agent**: a program that freezes a real match at a chosen minute, gives the model under it only the state known at that point, collects its read and predictions, then checks them against how the game actually went. The model under the agent is the one being measured; the agent controls the freeze point, hands over the partial state, and grades.

The agent runs the same loop for each match:

1. Pick a real match that has an **event timeline** (every goal, card, and substitution with a minute).
2. **Freeze** at a chosen minute and give the model **only the score and the events up to that minute** — nothing from after.
3. Ask for a **read plus predictions**: who is on top and why, the key threats, and specific predictions for the rest of the match — for example **who scores next** (or no more goals), the **final result** from here, and which side creates the **next clear chance** — each with a confidence.
4. **Reveal the real continuation** of the match.
5. **Grade** the predictions against what actually happened.
6. Repeat across many matches and many freeze minutes.

Keep the agent simple and fixed — it follows this loop, it does not invent its own goals. Its job is to freeze the state, collect the read and predictions, reveal what followed, and grade.

Two things make or break this project. First, **no future leakage**: cut the event timeline strictly at the freeze minute — a single event from after T sneaking into the snapshot ruins the test. Second, **gradable predictions**: a prediction must be specific enough to check. A safe, vague line like "it will stay competitive" must be flagged as un-gradable, not counted as correct — otherwise the model wins by saying nothing. Keep a separate "too vague to grade" count, as in the other projects.

The main knobs to sweep:
- **Freeze minute** (e.g., 20 / 45 / 70): later freezes give more information and should be easier — checking that the model actually gets better with more state is a basic sanity check.
- **State richness**: score-only vs. score + events vs. score + events + running stats. Does more state actually help, or just add noise?
- **The update test**: freeze the **same match** at several minutes and check whether the read changes in a sensible direction as new events arrive (e.g., after a red card, does it correctly shift?).

## Questions for the literature review

Before writing any code, read enough to answer these in a short paragraph each:

- Why is reasoning from a **partial, evolving state** harder than reasoning from a finished, fully described one?
- How do **live win-probability** models work, and why are score + time-remaining already a strong baseline that's hard to beat?
- How do you grade a **forward prediction** fairly (was it specific, did it come true, or was it just hedging)? How does calibration fit in?
- What simple **in-play baselines** exist (the leading team holds on, historical base rates from this scoreline and minute)?
- Is **momentum** a real, measurable thing, or partly a storytelling bias — and how would you tell?

Useful starting points to find and summarize: in-play / live win-probability modelling in football; forecasting evaluation and proper scoring; and work on reasoning under uncertainty with incomplete information. The output is a 1–2 page summary that ends with one line: "here is the gap Pulse fills."

## Five sources to use (event timeline / game state)

These are sources of the match event timeline you freeze at a minute. Part of the project is finding one, parsing it, and saving a clean, minute-stamped log per match. The key requirement is **event-level data with minutes**, so you can cut the state exactly at the freeze point without leaking the future.

1. **StatsBomb Open Data** — timestamped events, so you can cut cleanly at any minute. Best for building the frozen snapshot and for validating your pipeline.
2. **API-Football events** — goals, cards, and substitutions with minute and player; broad coverage on a free tier.
3. **Sofascore incidents + live stats** — minute-by-minute events plus running stats, good for the richer-state knob and for cross-checking.
4. **football-data.org** — scoreline and goals; clean but thinner on cards and subs.
5. **A World Cup 2026 source** (Sofascore / ESPN / API-Football) for fresh, contamination-free matches.

A good practice: build and test the freezing and grading on StatsBomb matches (clean, complete timelines), then move to the live World Cup source once you trust there's no future leakage.

## How to do it in general

Pick around **20–30 matches**, each frozen at a few minutes. Give the model only the pre-freeze state, collect the read and the specific predictions, then grade against the real continuation:

- **Next-goal accuracy**: did the side it expected to score next actually score next (or did the "no more goals" call hold)?
- **Final-result accuracy**: from the frozen state, did its predicted outcome match the real result?
- **Next-chance / momentum**: did the side it flagged create the next clear chance?

Then compute the headline numbers:

- **Accuracy by freeze minute**: does the model get better as it sees more of the game? It should.
- **Calibration**: if it says "70% likely," is it right about that often? Pool many predictions before reading this.
- **Vs. baseline**: beat a naive in-play baseline (the leader holds on; base rates for this scoreline and minute). Beating the baseline is the real bar — predicting "the team ahead at minute 70 wins" is already strong.
- **Update consistency**: across freezes of the same match, does the read move in sensible directions as events happen?

## Models and how they fit in

Use two open-source models, served with vLLM at temperature 0:

- **Qwen3.6-27B**
- **Gemma-4-31B**

These models sit **under the agent**. The agent freezes the state, collects the read and predictions, reveals the continuation, and grades; the model under it is the one reasoning and being measured. The same models can fill supporting roles:

- **The reasoner** (model being tested): reads the frozen state and gives the read plus predictions.
- **The input cleaner** (optional): the agent can use the model to turn the raw event log into a tidy "state so far" summary for the freeze point.

One important point: the **grade comes from the real continuation, not from a model's opinion.** The model produces the read; whether it was right is decided by what actually happened. Don't let the same model both predict and judge itself, and spot-check a sample by hand.

A note on temperature 0: it keeps runs reproducible, so any confidence the model attaches must be **stated in the text** and read out by the agent, rather than estimated by sampling many times.

One important rule: **every prompt must be kept.** Save the frozen state shown, the model's read and predictions, the real continuation, and each grade. Do not run freezes on the fly and throw them away. You need them stored so the run can be repeated, so results can be checked later, and so a grade can be traced back to the exact state the model saw. Treat the saved predictions as part of the project's output, not as a throwaway step.

## Tasks to complete

1. Restate the research question in your own words and read the starting papers.
2. Write the 1–2 page literature summary, focused on in-play prediction, baselines, and grading forward predictions.
3. **Find a website or API with a minute-stamped event timeline, and write a parser.** Save a clean log per match.
4. Build the freeze step: reconstruct the state (score + events) *as of the chosen minute*, with no future leakage.
5. Build the agent loop: give the model the frozen state and collect a read + specific predictions (next goal, final result, next chance) with confidence.
6. Build the grader against the real continuation, and separate gradable predictions from vague ones (track the "too vague" count). Build the naive in-play baseline.
7. Run on one model across the matches and freeze minutes; compute accuracy by freeze minute, calibration, and the gap over the baseline.
8. Add the second model and compare the two, and run the update test (same match frozen at several minutes).
9. Make the plots: accuracy by freeze minute per model, calibration per model, model vs. baseline, and update consistency.
10. Write a short report: question → method → results → how well the model reasons over a partial, changing game state, and present it.
