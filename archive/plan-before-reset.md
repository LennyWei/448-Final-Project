# Kingdoms — Multi-Agent Diplomacy Simulation

This plan records the research question and design decisions. The README is the starting point for running and reading the code.

## 1. Project purpose

CMPSC 448 final project: design, implement and evaluate a multi-agent AI system for a meaningful problem. The assignment explicitly permits social simulation and requires justification of multi-agent design, implementation details, metrics, baselines, results and lessons learned. Deadline: December 4, 2026, 11:59 PM; in-person TA demonstration during recitation that day. See `Final project-1.pdf` for the authoritative requirements.

**Research question:** Can independently self-interested kingdoms improve individual and collective welfare through bounded negotiation, especially when information is distributed and resources are scarce?

Real-world analogy: decentralized trade and diplomacy between parties with different resources, private needs, and competing interests. This is a stylized experiment, not a realistic economic forecast.

The purpose is to investigate whether collaboration helps, not to assume that it will outperform centralized allocation or simple heuristics.

## 2. Instructions for Codex

- Act as a coding partner and tutor. Explain the purpose of each component intuitively and concisely. Work incrementally, leaving room for the student to implement and understand it.
- Inspect existing repository files before proposing changes. Do not overwrite working code or build the whole project at once unless explicitly requested.
- Prioritize a working, measurable MVP over elaborate mechanics or graphics. The deadline is close.
- Start with a deterministic Python environment and fake agents; integrate the local LLM only after trade validation works.
- Keep model names, prompts, seeds, episode length, and negotiation settings configurable. Avoid unnecessary frameworks.
- Do not invent experimental results. Record actual runs, failures, timing and limitations.
- Suggested defaults below are provisional engineering choices, not fixed user requirements. Adjust based on small tests.

## 3. MVP environment

Three kingdoms, three resources (food, wood, iron). Each kingdom has a unique production specialization, inventory, per-turn needs, and its own objective. All need all three resources. No map, combat, population simulation, currency, or game engine required.

Illustrative starting configuration (tune after deterministic testing):

| Kingdom | Production per turn (food, wood, iron) | Needs per turn | Initial inventory |
|---|---|---|---|
| A | (12, 0, 0) | (3, 3, 3) | (3, 3, 3) |
| B | (0, 12, 0) | (3, 3, 3) | (3, 3, 3) |
| C | (0, 0, 12) | (3, 3, 3) | (3, 3, 3) |

This intentionally makes global supply sufficient in the normal case, but individual supply insufficient without trade. Vary production, demand and initial stocks in later scenarios. Inventories persist across turns. No negative balances. Unmet needs incur a score penalty through the satisfaction metric; no elimination mechanic in MVP.

Agent objective: maximize its own average resource satisfaction over the fixed episode, with leftover resources useful in future turns. All resource priorities are equal. No early victory, elimination, wealth target, or competitive bonus in V1. Optionally display final kingdom rankings by episode-average satisfaction, allowing ties. The episode terminates after exactly five economic turns by default, irrespective of scores. Do not directly tell every agent to maximize collective welfare. Measure community welfare externally to observe whether cooperation emerges.

Default observations: own inventory, own needs, own production, public kingdom specializations, public offer board, and recent completed trades. Other inventories and needs can be hidden in a configurable private-information condition; begin with public information for debugging. Do not accidentally leak private state through prompts. The environment always knows true state for validation.

## 4. Turn lifecycle and negotiation protocol

One episode = multiple economic turns (start with 5). Each turn:

1. Apply resource production.
2. Run the three negotiation rounds below.
3. Execute mutually agreed, feasible trades.
4. Consume resources up to each kingdom's needs, calculate scores, persist remaining inventory.

### Round 1 — Offers

Each agent sees the same public board snapshot (initially empty), plus its permitted private observations. It submits up to two targeted bilateral offers, or none. Every response is collected before revealing the new public board.

### Round 2 — Negotiation

Every agent sees the Round 1 board. It can accept, reject, or counter offers addressed to it, including multiple decisions in one structured response. A counteroffer replaces the original offer and reverses the proposer/recipient roles. No new unrelated offers in MVP. Missing responses count as rejection/expiry. Reveal all decisions together. Round 2 acceptances create provisional agreements, not immediate inventory changes.

### Round 3 — Final decisions

Agents see the updated board and accept or reject counteroffers addressed to them. No new offers or counters. Provisional agreements from Round 2 remain binding; original offers not accepted or explicitly countered expire. After this round, close negotiation.

**One model call per agent per round** (at most 9 calls per turn with three kingdoms). Skip calls when no legal decision exists, and log actual counts. No unbounded conversations or repair loops. All agents act from a frozen snapshot of the relevant round; sequential inference is acceptable and does not imply sequential visibility. True parallel inference is optional and must be benchmarked rather than assumed faster.

Use a public board with stable offer IDs assigned by Python, not the model. A trade specifies proposer, recipient, offered resource quantities and requested quantities. Initial proposal itself is consent to its exact terms; acceptance by the recipient establishes mutual consent. Counteroffers require consent from the original proposer. No unilateral transactions, automatic acceptance, or arbitrary LLM state updates.

### Trade settlement

Keep the environment authoritative. Validate schema, positive integer quantities, known resources, valid participants, ownership of decisions, offer status, and available inventory. Reject invalid actions safely; log them. No self-trades, duplicate execution, or negative balances.

For the MVP, settle accepted trades atomically one at a time against current balances, using a seeded shuffled order (same policy across methods). If either side lacks resources, reject the entire trade and record a settlement conflict. Do not partially fulfill trades. This simple rule can be order-dependent; document it and measure conflicts. Initially do not allow spending expected incoming goods in proposals. Optional improvement: reserve commitments or implement simultaneous net settlement with explicit feasibility checks. Do not support multilateral atomic trades until bilateral trading is reliable.

Example offer: A gives B 3 food; B gives A 3 wood. In Round 2 B may accept or counter with 4 food for 3 wood. If countered, A makes the final choice in Round 3.

## 5. Local model integration

Use Ollama with an interchangeable model adapter. Start with a small fast model, e.g. Liquid AI LFM2.5 1.2B Instruct if available in the installed Ollama registry, or Qwen3.5 0.8B / 2B. Escalate to 4B only if needed. Exact model tags and hardware compatibility must be verified locally; these candidates are not guaranteed to be fastest. No training or fine-tuning needed. Assuming RTX 3070 8 GB VRAM, keep context short and check GPU residency with `ollama ps`.

One loaded model can serve all kingdoms; each has separate prompts, observations and memory. Keep model loaded, disable reasoning mode where supported, constrain output with a JSON schema, use small output budgets, low temperature for initial debugging, and log inference latency and token counts. Do not assume seeds guarantee deterministic LLM output.

Suggested interface: `agent.decide(observation, phase) -> action_batch`. Use a common interface for LLM, heuristic and scripted agents. Model only chooses actions; Python computes all state transitions and scores.

Example Round 1 output (environment supplies sender and assigns IDs):

```json
{"offers":[{"recipient":"B","give":{"food":3},"receive":{"wood":3}}]}
```

Example Round 2 output (counter quantities from responding kingdom's perspective):

```json
{"decisions":[{"offer_id":"t1-o2","action":"accept"},{"offer_id":"t1-o3","action":"counter","give":{"wood":3},"receive":{"food":4}}]}
```

Round 3 output uses only accept/reject decisions. Permit empty arrays. Define phase-specific schemas. An optional short message can communicate intent, but avoid lengthy reasoning and history. Do not rely on natural-language parsing for transactions. On malformed output or timeout, record failure and use no-op rather than unlimited retries.

Before running full episodes, benchmark a handful of fixed negotiation tasks with known sensible answers: surplus exchange, shortage avoidance, invalid offers, multiple offers, counteroffer interpretation. Measure validity rate, decision quality, median latency and total tokens. Warm up the model first. Choose the smallest model with adequate task performance.

## 6. Evaluation

### Evaluation-first implementation

Build a reusable `run_episode(config, agents, seed)` engine and two thin entry points: demonstration mode (human-readable board, inventories, trade trace) and headless evaluation mode (no interactive output, automatic reset, concise progress and structured logs). Both must use identical economic and negotiation rules. No model training or parameter updates occur between episodes; reset inventories, board and agent memory. Within-episode adaptation through observations is allowed.

Implement the headless runner and tests with scripted agents before integrating the LLM. Generate a fixed scenario suite and run each method on the same scenario IDs. Separate environment randomness from settlement randomness and model sampling. Start with deterministic public-information scenarios and equal needs/weights; then add seeded variable production and scarcity, followed by private information only if the core works. No bandits in V1.

Suggested CLI (proposed interface): `python evaluate.py --methods no_trade heuristic llm --episodes 10 --turns 5 --seed 42`. Support selecting methods independently, saving results incrementally after each episode, and resuming completed scenario/method pairs. Log actual inference calls, failures, runtime, model tag, settings and scenario seed. Keep model loaded; avoid unbounded retries. Benchmark sequential inference first; optional batching/concurrency only if measured faster.

Write `episodes.csv` (one row per method/scenario with welfare, minimum kingdom satisfaction, fairness gap, runtime, calls and failures), `turns.csv` (one row per kingdom/turn with satisfaction and inventories), and optional JSONL negotiation traces. Save run configuration alongside outputs. Produce summary tables and plots from saved results without rerunning inference. Report mean, SD, sample count and paired welfare differences; plot welfare by turn, welfare by method, and runtime/calls. Use episode rather than individual turn as the independent experimental unit.

Test resource conservation, nonnegative inventories, correct scoring and termination, no trade/known beneficial trade, rejected/countered/expired offers, overspending, frozen board visibility, deterministic scripted runs and reset isolation. Run many cheap scripted/heuristic episodes if useful; for LLMs start with one episode, then 3–5 pilots, then 10+ paired episodes as measured runtime permits. Do not confuse environment tests with empirical model evaluation.


### Comparison systems

1. No trade: independent kingdoms; lower-bound reference.
2. Rule-based decentralized trade: offer surplus for shortages; accept feasible offers that improve own immediate need satisfaction; use the same board, rounds and settlement rules. Specify heuristic exactly in report.
3. LLM decentralized negotiation: full MVP.
4. Single centralized LLM: same model chooses trades for all kingdoms with one centralized decision process; validate mutual resource feasibility, not independent consent. Important comparator to address the assignment's single-system question. In public-information experiments give it the same information available collectively to decentralized agents. A full-information central allocator in private-information scenarios is a privileged reference, not a perfectly matched baseline.
5. Optional oracle: simple deterministic optimization or exhaustive search on a tiny scenario to estimate attainable welfare. Not required for MVP.

Implement 1–3 first, then 4 before optional features. The centralized LLM should use the same economic rules; report different objectives/information and inference budgets. A centralized welfare-maximizer is not equivalent to autonomous self-interested agents; interpret the contrast as a comparison of governance mechanisms, not a clean causal architecture comparison. For a closer collaboration ablation, compare decentralized LLM agents with counteroffers enabled versus disabled, with matched scenarios and report call budgets.

### Primary metrics

- Individual turn satisfaction = sum over resources of `min(stock_before_consumption, need) / need`, divided by number of resource types with positive need. Each resource weighted equally. Values 0–1.
- Collective welfare = mean individual satisfaction across all kingdoms and turns; report as percentage. This is a defined proxy, not a claim about actual human welfare.
- Fairness = minimum kingdom episode satisfaction and gap between highest/lowest kingdom averages.
- Efficiency = wall-clock runtime, model calls, input/output tokens if available; report welfare alongside cost.
- Mechanism diagnostics = proposed/accepted/executed trades, counteroffers, invalid action rate, settlement conflicts, shortages, remaining resources.

### Experimental procedure

Use reproducible scenario configurations/seeds and pair the same starting states and shocks across methods. Generate synthetic test scenarios (balanced production, variable production, scarcity/shocks). Keep resource priorities equal; asymmetric needs are optional later. Keep a few scenarios separate from prompt tuning. Start with 1 turn and 1 episode, then 3–5 pilot episodes, then expand to 10+ paired episodes if runtime permits. Report actual sample size, mean and variability (e.g. SD), and paired differences; avoid overclaiming statistical significance with small samples.

Runtime estimate: 3 kingdoms × 3 rounds × 5 turns × 10 episodes = at most 450 LLM calls per decentralized condition. At a hypothetical 1 second/call, 7.5 minutes; at 3 seconds/call, 22.5 minutes. Measure on actual hardware before choosing scale. More models and baselines add runtime. No need to promise hundreds of episodes.

Primary figures: welfare by method (with variability), satisfaction by kingdom or turn, and runtime/calls by method. Include one real negotiation trace and discuss successes and failures. Negative results are valid findings.

## 7. Optional extensions — only after MVP + evaluation

### Information asymmetry (highest priority)

Hide other kingdoms' exact needs/inventories, leaving public specialization, offer board and trade history. Compare public/private information conditions. Agents infer interests through offers. Avoid adding deception or trust scores initially; public messages need not be factual, but the environment validates actions.

### Bandit faction / collective defense (post-V1 only)

Initially implement bandits as a seeded external hazard, not an LLM. Simple version: random raid removes bounded stock before negotiations, creating scarcity. More interesting version: kingdoms can commit iron to a public defense pool through a separate optional action in Round 1. If total contributions reach a threshold, all kingdoms avoid a known potential raid; otherwise losses occur according to a fixed rule. Contributions are spent regardless of success, reserve them before trading and use identical threat schedules across methods. This creates a free-rider problem without combat. Clearly document timing, contribution costs, protection threshold and loss rules; pilot to make cooperation worthwhile but individually costly. Measure protection rate, contributions, individual welfare and collective welfare. Add an intelligent bandit faction only if enough time remains; its role and objective are not yet finalized.

Other stretch features: adjustable negotiation depth (e.g. 2/3/4 rounds, measure welfare vs inference cost; 4 rounds adds another counteroffer stage), long-term agreements, reputation, multilateral trades, more kingdoms. Avoid these until core results exist.


## 8. Scope decisions and open questions

User-selected direction: medieval kingdoms, self-interested agents, simultaneous public-board negotiation with three bounded rounds, local interchangeable LLMs, equal resource priorities, fixed-horizon MVP without a victory threshold, and no bandits in V1. Wildcard faction and competitive victory conditions are deferred. Suggested rather than mandated: three kingdoms/resources, initial quantities, bilateral trade only, scoring, episode size, optional privacy condition, settlement order and bandit mechanics. The recorded V1 results are in `results/`. The README gives the commands to reproduce the evaluation, plot the data, and replay the demo.
