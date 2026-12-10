# Decisions

## Week 1

**Run conditions.** Everything below was produced on:

- machine: MacBook Pro, Apple M2 Pro, 16 GB RAMp
- model: qwen3:4b-instruct
- served by: Ollama, one request at a time, locally
- date: 2026-09-16


UPDATE:

**Run conditions.**

- machine: MacBook Pro, Apple M2 Pro, 16 GB RAM
- model: qwen3:4b-instruct
- served by: Ollama, one request at a time, locally
- first-call measurement date: 2026-10-28
- full variance sweep and cost measurement date: 2026-12-10
- reference recording date: 2026-08-10

Every number in this file is meaningless without those four lines, so they
are stated once here and referred to rather than repeated.

### 1. Machine and model set

I am running the required plus optional model set.

[If you could not run the optional models, say so and say what you will do
before week 9. This is a constraint on your project, not a failure, and
naming it now is worth more than discovering it in week 9.]

### 2. The first call

| | |
| --- | --- |
| finish reason | stop |
| prompt tokens | 24 |
| completion tokens | 45 |
| elapsed | 2.989 s|

One sentence on the finish reason: what my program would do differently if
it came back as a truncation rather than a normal stop.

If the finish reason came back as length instead of stop, I would 
treat the answer as potentially truncated rather than as a normally 
completed response.



[...]

### 3. Variance

Full live sweep measured on 2026-12-10 using `qwen3:4b-instruct`.

| cell | distinct (recording) | distinct (mine) | median latency (mine) |
|---|---:|---:|---:|
| closed_short, t=0.0 | 1/12 | 1/6 | 0.06 s |
| closed_short, t=1.0 | 1/12 | 1/6 | 0.06 s |
| open_short, t=0.0 | 1/12 | 1/6 | 0.66 s |
| open_short, t=1.0 | 5/12 | 6/6 | 0.66 s |
| open_list, t=0.0 | 1/12 | 1/6 | 0.67 s |
| open_list, t=1.0 | 11/12 | 6/6 | 0.63 s |
| open_reasoning, t=0.0 | 1/12 | 1/6 | 3.73 s |
| open_reasoning, t=1.0 | 12/12 | 6/6 | 3.88 s |

Which cell still returns a single answer at temperature 1.0, and why that one:

`closed_short` still returned one distinct answer because the prompt is highly 
constrained and asks for a single factual one-word response. Increasing the temperature 
does not necessarily create visible variation when there are very few plausible outputs.

Which cells a test asserting exact string equality would pass on, and what that tells 
me about testing this system:

An exact-string test expecting the repeated answer would pass on all four cells 
at temperature 0.0 and on `closed_short` at temperature 1.0. It would not reliably 
pass on the remaining three cells at temperature 1.0. This shows that exact string 
equality is useful for constrained, repeatable outputs but is not reliable for more 
open-ended generative responses.

**The sentence that carries into week 10.**
 [One sentence about when you can and cannot rely on repeating an output. 
 Week 10 will ask you to find this again. It should not say "the model is random", 
 because your own table shows otherwise in most cells.]

Exact output repetition can be relied on when repeatability has been established 
under sufficiently constrained prompts and generation settings, but it cannot be 
assumed for more open-ended generation, especially at higher temperatures.


### 4. The cold start

Measured on 2026-12-10 using `qwen3:4b-instruct`.

- cold call: 1.51 s
- warm call: 0.07 s
- ratio: 22.5x

What this implies for a system that uses more than one model, and what I will do about it:

Switching between models inside one request can add significant latency if a model has to be loaded before it can answer. I would therefore avoid unnecessary switching and, where possible, select the appropriate model at the start of the request or keep frequently used models resident if memory allows.

### 5. Cost, estimated

A 200-case golden set, at the token cost of my long case (38 input tokens and 200 output tokens, measured on 2026-12-10):

|            |  one run | nightly for the semester |
| ---------- | -------: | -----------------------: |
| small tier | 0.03352€ |                    €3.28 |
| large tier | €2.49120 |                  €244.14 |

Estimates against the price list dated 2026-08-10, not measurements. Running locally, my actual API cost was zero.

Which tier I would run nightly, which I would run before a release, and why not the same one for both:

I would use the small tier for nightly evaluations to keep recurring costs low. Before an important release, I would consider the large tier if its additional capabilities improve the evaluation and justify the higher cost. I would also ensure that the model being deployed is tested directly.

### Deferred

No required practical or homework tasks were deferred. The optional extension exercises were not completed.




# Week 2: a structured-output extractor, measured

Copy this into your `DECISIONS.md` and fill it in.

---

## Week 2

**Run conditions.** model: qwen3:4b-instruct | temperature: 0.0 |
prompt versions: week02-zero-shot-v1 and week02-few-shot-v1,
plus the named sensitivity variants | served locally |
date: 2026-12-10 | scored on: the recording and my own machine.

Reference recording date: 2026-08-10.

### 1. The output contract

The conventions I chose, and why:

- due_date, when the message states no date: null (None in Python).
- due_date, when the message states only a relative expression: null,
  because a relative expression is not an explicit calendar date.
- Explicit calendar dates are represented using the ISO 8601 format
  YYYY-MM-DD to keep the output consistent across languages.
- quote: a non-empty substring copied character for character from the
  original message, without translation or normalization.
- A record that fails validation is counted as incorrect on all four
  fields and increases the invalid record count.

Empty strings and strings such as "null" are not equivalent to None.
A correctly formatted but incorrect calendar date also counts as wrong.

Counting invalid records prevents the reported scores from improving
artificially when the model produces outputs that cannot be parsed.

### 2. Zero-shot, per field

| field           | correct | of |
|-----------------|--------:|---:|
| category        |       9 | 10 |
| urgency         |      10 | 10 |
| due_date        |       7 | 10 |
| quote           |      10 | 10 |
| invalid records |       0 | 10 |

My live per-field scores agreed with the reference recording.

The main failures were invented due dates in REQ-01, REQ-05 and
REQ-10, and the incorrect category in REQ-08.

The live baseline used 4058 input tokens and 525 output tokens,
with an elapsed time of 14.1 seconds over ten documents.

The estimated small-tier cost per thousand calls was 0.12316 EUR,
against the price list dated 2026-08-10.

My prediction, written before Block 3: examples will help most on
the due_date field because they demonstrate when to return null
instead of inventing a calendar date from a relative expression.

### 3. Few-shot

Examples chosen, and the job each one does:

| example | why it is in the block | field it should move |
|---------|------------------------|----------------------|
| EX-02 | French message about a blocked lift and a safety risk | category, urgency |
| EX-04 | Information-only message with a relative date expression | urgency, due_date |
| EX-05 | French billing message with an explicit calendar date | category, due_date |
| EX-01 | Access problem that does not completely block the user | category, urgency |

All four examples were taken from EXAMPLE_POOL rather than DOCS,
keeping the examples separate from the evaluation documents.

| field    | zero-shot | few-shot | move |
|----------|----------:|---------:|-----:|
| category |      9/10 |     9/10 |   +0 |
| urgency  |     10/10 |    10/10 |   +0 |
| due_date |      7/10 |     8/10 |   +1 |
| quote    |     10/10 |     9/10 |   -1 |
| invalid  |         0 |        0 |   +0 |

My prediction was correct: the due_date field improved by one
correct extraction. However, the quote field lost one correct
extraction, so the improvement came with a trade-off.

The live per-field results agreed with the reference recording.

### 4. What got worse

The quote field decreased from 10/10 to 9/10. In REQ-04, the
few-shot output failed the verbatim substring check.

A possible explanation is that the examples influenced how the
model selected and reproduced quotes. Although the example quotes
were valid substrings, their presentation may have encouraged a
different copying behaviour.

Looking at the individual failures, the invented due date in
REQ-01 was corrected. However, REQ-05 and REQ-10 still contained
invented dates, and REQ-08 was still incorrectly classified as
access instead of hardware.

The few-shot prompt therefore fixed one error but introduced a
new quote error. It did not improve every field.

### 5. What the examples cost

- extra input tokens per call: 364
- per thousand calls: 364000 input tokens
- estimated euros per thousand calls on the small tier: 0.07280 EUR,
  against the price list dated 2026-08-10.

Estimate, not a measurement of actual monetary cost.

### 6. Ship it or not

I would currently keep the zero-shot variant. The few-shot variant
improved the due_date field but made the quote field worse, while
also adding 364 input tokens to every call.

The zero-shot variant is cheaper and preserves the perfect quote
score observed in this experiment.

I would reconsider this decision if a larger evaluation set showed
that the examples consistently improved date extraction without
introducing additional quote errors.

Ten documents are not enough to confidently establish that either
variant is generally better.

### Sensitivity variant

Since I completed the practical at home, I implemented and tested
all four variants, following the instructor's forum recommendation.

The few-shot prompt was used as the baseline.

| field    | baseline | role | reordered | no_delimiter | english_only |
|----------|---------:|-----:|----------:|-------------:|-------------:|
| category |     9/10 | 9/10 |      9/10 |         9/10 |         9/10 |
| urgency  |    10/10 |10/10 |     10/10 |         9/10 |         9/10 |
| due_date |     8/10 | 7/10 |      8/10 |         8/10 |         7/10 |
| quote    |     9/10 | 9/10 |      9/10 |         7/10 |         9/10 |
| invalid  |        0 |    0 |         0 |            0 |            0 |

**Role**

Added the instruction "You are a senior service desk analyst."

The due_date score decreased by one. The other fields remained
unchanged. Adding a persona did not provide a measurable benefit
in this experiment.

**Reordered**

Reversed the order of the four examples without changing their
content.

My prediction before running this variant was that changing the
order would have little effect because the instructions and the
examples themselves remained unchanged.

None of the field scores changed, which agrees with my prediction.

**No delimiter**

Combined the instructions and document into a single user message
instead of separating them into system and user messages.

The urgency score decreased by one and the quote score decreased
by two. Separating instructions from input data is therefore worth
preserving in this system.

**English only**

Replaced the non-English examples with English examples, keeping
four examples in total. EX-01 was repeated because the example
pool contains only three distinct English examples.

The urgency and due_date scores each decreased by one.

Field errors by language:

| language | documents | baseline errors | english_only errors |
|----------|----------:|----------------:|--------------------:|
| English  |         5 |               2 |                   3 |
| French   |         3 |               2 |                   3 |
| German   |         2 |               0 |                   0 |

The number of errors increased for both English and French
documents. However, the sample is too small to conclude that
English-only examples specifically disadvantage non-English users.

A larger and more balanced multilingual evaluation set, with
comparable examples and document types, would be needed to support
that conclusion.

The reordered and no_delimiter variants were measured live because
their implementations differ from the supplied recorded variants.

### The gold set

Ten cases written to artifacts/goldset.json, tagged by language,
with an expected_behavior sentence for each case.

One thing my scorer cannot currently detect:

The quote scorer can verify that a quote appears verbatim in the
original document, but it cannot determine whether that quote
actually provides relevant evidence for the urgency classification.

### Deferred

No required practical or homework tasks were deferred.

The optional extension exercises were not completed.



















