"""Simulate three kingdoms with trade, without trade, or under both policies."""

import argparse
import os
import re
import sys
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from random import Random
from statistics import mean
from time import perf_counter

from diplomat import MODEL, RESOURCES, speak


# Each tuple follows the order food, wood, iron. Production repeats each turn.
#                         production   needs       starting stock
KINGDOMS = {
    "Alder":            ((7, 2, 1), (3, 3, 3), (1, 1, 0)),
    "Blurgon":            ((2, 7, 2), (4, 3, 2), (0, 1, 1)),
    "Caneworth":            ((2, 2, 6), (3, 4, 2), (1, 0, 1)),
}
TURNS = 5
NANOSECONDS_PER_SECOND = 1_000_000_000

KINGDOM_COLORS = {
    "Alder": "92",      # Bright green
    "Blurgon": "96",    # Bright cyan
    "Caneworth": "95",  # Bright magenta
}
RESOURCE_EMOJIS = {"food": "🌾", "wood": "🌲", "iron": "⚙️"}
RESOURCE_WORD = re.compile(r"\b(?:" + "|".join(RESOURCE_EMOJIS) + r")\b", re.IGNORECASE)


def console_colors():
    if not sys.stdout.isatty() or os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb":
        return {}

    if sys.platform == "win32":
        import ctypes
        import msvcrt
        from ctypes import wintypes

        # Enable ANSI escape sequences in the Windows console.
        console = ctypes.windll.kernel32
        try:
            handle = wintypes.HANDLE(msvcrt.get_osfhandle(sys.stdout.fileno()))
        except OSError:
            return {}
        mode = wintypes.DWORD()
        enable_virtual_terminal_processing = 0x0004
        if not console.GetConsoleMode(handle, ctypes.byref(mode)) or not console.SetConsoleMode(
            handle, mode.value | enable_virtual_terminal_processing
        ):
            return {}

    return KINGDOM_COLORS


def print_console(line, color=None):
    display = RESOURCE_WORD.sub(lambda word: f"{RESOURCE_EMOJIS[word[0].lower()]} {word[0]}", line)
    encoding = sys.stdout.encoding
    if encoding:
        try:
            display.encode(encoding)
        except UnicodeEncodeError:
            display = line.encode(encoding, errors="replace").decode(encoding)
    if color:
        display = f"\033[{color}m{display}\033[0m"
    print(display, flush=True)


# an offer dataclass
@dataclass
class Offer:
    id: str
    sender: str
    recipient: str
    give: str
    give_amount: int
    want: str
    want_amount: int
    status: str

    def describe(self):
        return (f"{self.id}: {self.sender} offers {self.recipient} {self.give_amount} {self.give} "
                f"for {self.want_amount} {self.want}.")


def make_offer(board, turn, sender, recipient, action, stocks, status):
    """Record feasible terms. An invalid proposal leaves the board untouched."""
    give, want = action.get("give"), action.get("want")
    amount, price = action.get("give_amount"), action.get("want_amount")
    if not isinstance(recipient, str) or recipient == sender or recipient not in stocks:
        return None
    if give == want or give not in RESOURCES or want not in RESOURCES:
        return None
    if type(amount) is not int or type(price) is not int or min(amount, price) < 1:
        return None
    if amount > stocks[sender][give]:
        return None

    key = f"T{turn}-{len(board) + 1}"
    board[key] = Offer(key, sender, recipient, give, amount, want, price, status)
    return board[key]


def apply_action(board, turn, phase, waiting, name, action, stocks):
    """Update the board for one action and return its public transcript line."""
    if not isinstance(action, dict):
        return f"{name}'s action was unreadable."

    if phase == "Opening":
        offer = make_offer(board, turn, name, action.get("to"), action, stocks, "open")
        return offer.describe() if offer else f"{name}'s opening offer had invalid or unaffordable terms."

    # Multiple decisions can reference one ID. Only its first valid answer takes effect.
    offer_id = action.get("offer")
    original = board.get(offer_id) if isinstance(offer_id, str) else None
    if not original or original.recipient != name or original.status != waiting:
        return f"{name} cannot answer that offer."

    choice = action.get("choice")
    if choice == "decline":
        original.status = "declined"
        return f"{name} declines {offer_id}."
    if choice == "accept":
        if stocks[name][original.want] < original.want_amount:
            return f"{name} cannot afford to accept {offer_id}."
        original.status = "agreed"
        return f"{name} accepts {offer_id}."
    if choice == "counter" and phase == "Counteroffers":
        counter = make_offer(board, turn, name, original.sender, action, stocks, "counter")
        if counter:
            original.status = "replaced"
            return f"Counter to {offer_id}. {counter.describe()}"
        return f"{name}'s counter had invalid or unaffordable terms."
    return f"{name}'s decision is unavailable in this phase."


# main running function
def counsel(turn, turns, stocks, production, needs, memories, rng, *, colors=None, evaluations=None):
    board = {}
    transcript = []
    if colors is None:
        colors = console_colors()

    def announce(line, name=None):
        transcript.append(line)
        print_console("  " + line, colors.get(name))

    # 3 phases
    for phase in ("Opening", "Counteroffers", "Final answers"):
        print(f"\n{phase} (simultaneous)", flush=True)
        waiting = "counter" if phase == "Final answers" else "open"
        snapshot = tuple(transcript)
        requests = {}
        
        # concurrency
        with ThreadPoolExecutor(max_workers=len(KINGDOMS)) as pool:
            for name in KINGDOMS:
                pending = {
                    key: f"{key} from {offer.sender}: you would pay {offer.want_amount} {offer.want} "
                         f"and get {offer.give_amount} {offer.give}."
                    for key, offer in board.items() if offer.recipient == name and offer.status == waiting
                }
                if phase == "Final answers" and not pending:
                    continue
                notes = {"turn": turn, "total_turns": turns, "your_stock": stocks[name],
                         "your_production": production[name], "your_needs": needs[name],
                         "your_memory": list(memories[name])}
                partners = [other for other in KINGDOMS if other != name]
                requests[name] = pool.submit(speak, name, partners, phase, notes, snapshot, pending) # LLM REQUEST
                
            # Submit the whole phase before waiting. No response enters another speaker's prompt.
            replies = {name: request.result() for name, request in requests.items()}
            
        transcript.append(f"[{phase} - simultaneous statements]")

        if not replies:
            announce("No counteroffers await a final answer.")
        
        # applies the actions and announces them
        for name, reply in replies.items():
            if evaluations is not None:
                evaluations.append({**reply.get("ollama_metrics", {}), "unreadable": "error" in reply})
            if "error" in reply:
                announce(f"{name}'s reply could not be read ({reply['error']}).", name)
            for remark in reply["remarks"]:
                announce(f'{name} to {remark["to"]}: {remark["message"]}', name)
            for action in reply["actions"]:
                announce(apply_action(board, turn, phase, waiting, name, action, stocks), name)

        if phase != "Opening":
            for offer in board.values():
                if offer.status == waiting:
                    offer.status = "expired"
                    announce(f"{offer.id} expired without an answer.")

    # Two agreements can promise the same stock. Check both payments before moving anything.
    agreements = [offer for offer in board.values() if offer.status == "agreed"]
    rng.shuffle(agreements)
    for offer in agreements:
        seller, buyer = stocks[offer.sender], stocks[offer.recipient]
        if seller[offer.give] < offer.give_amount or buyer[offer.want] < offer.want_amount:
            announce(f"{offer.id} could not settle.")
            continue
        seller[offer.give] -= offer.give_amount
        buyer[offer.give] += offer.give_amount
        buyer[offer.want] -= offer.want_amount
        seller[offer.want] += offer.want_amount
        announce(f"{offer.id} traded as agreed.")
    return transcript


def print_evaluation(evaluations, elapsed):
    def token_total(field):
        counts = [call[field] for call in evaluations if field in call]
        return f"{sum(counts):,}" if counts else "n/a"

    def average_seconds(field):
        durations = [call[field] for call in evaluations if field in call]
        return f"{mean(durations) / NANOSECONDS_PER_SECOND:.2f} s" if durations else "n/a"

    timed_generations = [call for call in evaluations if call.get("eval_duration", 0) > 0 and "eval_count" in call]
    generation_seconds = sum(call["eval_duration"] for call in timed_generations) / NANOSECONDS_PER_SECOND
    timed_tokens = sum(call["eval_count"] for call in timed_generations)
    generation_rate = f"{timed_tokens / generation_seconds:,.1f} tokens/s" if generation_seconds else "n/a"
    unreadable = sum(call["unreadable"] for call in evaluations)
    finish_reasons = Counter(call.get("done_reason", "unreported") for call in evaluations)

    print("\nRun evaluation")
    print(f"  Model: {MODEL}")
    print(f"  Elapsed: {elapsed:.2f} s | Requests: {len(evaluations)} | Unreadable replies: {unreadable}")
    print(f"  Tokens reported: {token_total('prompt_eval_count')} prompt | {token_total('eval_count')} generated")
    print(f"  Mean Ollama request time: {average_seconds('total_duration')}")
    print(f"    Load: {average_seconds('load_duration')} | Prompt: {average_seconds('prompt_eval_duration')} "
          f"| Generation: {average_seconds('eval_duration')}")
    print(f"  Generation speed: {generation_rate}")
    if finish_reasons:
        reasons = ", ".join(f"{reason} ({count})" for reason, count in sorted(finish_reasons.items()))
        print(f"  Finish reasons: {reasons}")


def run(turns, *, trade=True):
    started = perf_counter()
    colors = console_colors()
    production, needs, stocks = {}, {}, {}
    evaluations = []
    
    for name, (output, demand, initial) in KINGDOMS.items():
        production[name] = dict(zip(RESOURCES, output))
        needs[name] = dict(zip(RESOURCES, demand))
        stocks[name] = dict(zip(RESOURCES, initial))
        
    
    memories = {name: deque(maxlen=2) for name in KINGDOMS}
    scores = {name: [] for name in KINGDOMS}
    rng = Random(42)
    turn_label = "Council" if trade else "No-trade turn"
    
    for turn in range(1, turns + 1):
        # PRODUCE
        print(f"\n=== {turn_label} {turn} of {turns} ===", flush=True)
        for name, stock in stocks.items():
            for resource in RESOURCES:
                stock[resource] += production[name][resource]
                
                
        transcript = []
        if trade:
            transcript = counsel(turn, turns, stocks, production, needs, memories, rng,
                                 colors=colors, evaluations=evaluations)
        
        # CALCULATE PROSPERITY
        print("\nAfter consumption")
        for name, stock in stocks.items():
            # Fulfilling half the iron need counts the same as fulfilling half the food need.
            fractions = []
            for resource, need in needs[name].items():
                used = min(stock[resource], need)
                stock[resource] -= used
                if need:
                    fractions.append(used / need)
            prosperity = mean(fractions) if fractions else 1.0
            scores[name].append(prosperity)
            memories[name].append({"council": turn, "public_record": transcript,
                                   "your_prosperity": round(prosperity, 3)})
            inventory = " | ".join(f"{stock[resource]} {resource}" for resource in RESOURCES)
            print_console(f"  {name}: {prosperity:.0%} prosperity, stock {inventory}", colors.get(name))
    averages = {name: mean(history) for name, history in scores.items()}
    print("\nAverage prosperity")
    for name, average in averages.items():
        print_console(f"  {name}: {average:.1%}", colors.get(name))
    print(f"  Overall: {mean(averages.values()):.1%}")
    if trade:
        print_evaluation(evaluations, perf_counter() - started)
    return averages


def run_episodes(turns, episodes, policy):
    if episodes == 1 and policy != "both":
        run(turns, trade=policy == "trade")
        return

    policies = ("no-trade", "trade") if policy == "both" else (policy,)
    results = {}
    for current_policy in policies:
        episode_scores = []
        for episode in range(1, episodes + 1):
            print(f"\n=== {current_policy} | Episode {episode} of {episodes} ===", flush=True)
            episode_scores.append(run(turns, trade=current_policy == "trade"))
        results[current_policy] = episode_scores

    colors = console_colors()
    overall_averages = {}
    print("\nExperiment results")
    print(f"  Episodes per policy: {episodes} | Turns per episode: {turns}")
    for current_policy, episode_scores in results.items():
        print(f"\n{current_policy}")
        episode_averages = [mean(scores.values()) for scores in episode_scores]
        for episode, average in enumerate(episode_averages, start=1):
            print(f"  Episode {episode} overall: {average:.1%}")
        print("  Average across episodes")
        for name in KINGDOMS:
            average = mean(scores[name] for scores in episode_scores)
            print_console(f"    {name}: {average:.1%}", colors.get(name))
        overall_averages[current_policy] = mean(episode_averages)
        print(f"    Overall: {overall_averages[current_policy]:.1%}")

    if policy == "both":
        difference = overall_averages["trade"] - overall_averages["no-trade"]
        print(f"\nTrade minus no trade: {difference * 100:+.1f} percentage points overall")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--turns", type=int, default=TURNS, help="turns per episode (default: %(default)s)")
    parser.add_argument("--episodes", type=int, default=1, help="episodes per policy (default: %(default)s)")
    parser.add_argument("--policy", choices=("trade", "no-trade", "both"), default="trade",
                        help="run the Ollama trade policy, the no-trade baseline, or both (default: %(default)s)")
    args = parser.parse_args()
    if args.turns < 1:
        parser.error("--turns must be positive")
    if args.episodes < 1:
        parser.error("--episodes must be positive")
    try:
        run_episodes(args.turns, args.episodes, args.policy)
    except RuntimeError as error:
        parser.exit(1, f"{error}\n")
