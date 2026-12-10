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
