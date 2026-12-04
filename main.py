"""Run one council of three kingdoms. Edit the settings below to try a different economy."""

import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from random import Random
from statistics import mean

from diplomat import RESOURCES, speak


# Each tuple follows the order food, wood, iron. Production repeats each turn.
#                         production   needs       starting stock
KINGDOMS = {
    "Alder":            ((7, 2, 1), (3, 3, 3), (1, 1, 0)),
    "Blurgon":            ((2, 7, 2), (4, 3, 2), (0, 1, 1)),
    "Caneworth":            ((2, 2, 6), (3, 4, 2), (1, 0, 1)),
}
TURNS = 5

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
def counsel(turn, turns, stocks, production, needs, memories, rng):
    board = {}
    transcript = []

    def announce(line):
        transcript.append(line)
        print("  " + line, flush=True)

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
            if "error" in reply:
                announce(f"{name}'s reply could not be read ({reply['error']}).")
            for remark in reply["remarks"]:
                announce(f'{name} to {remark["to"]}: {remark["message"]}')
            for action in reply["actions"]:
                announce(apply_action(board, turn, phase, waiting, name, action, stocks))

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


def run(turns):
    production, needs, stocks = {}, {}, {}
    
    for name, (output, demand, initial) in KINGDOMS.items():
        production[name] = dict(zip(RESOURCES, output))
        needs[name] = dict(zip(RESOURCES, demand))
        stocks[name] = dict(zip(RESOURCES, initial))
        
    
    memories = {name: deque(maxlen=2) for name in KINGDOMS}
    scores = {name: [] for name in KINGDOMS}
    rng = Random(42)
    
    for turn in range(1, turns + 1):
        # PRODUCE
        print(f"\n=== Council {turn} of {turns} ===", flush=True)
        for name, stock in stocks.items():
            for resource in RESOURCES:
                stock[resource] += production[name][resource]
                
                
        # COUNSEL AND NEGOCIATE
        transcript = counsel(turn, turns, stocks, production, needs, memories, rng)
        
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
            print(f"  {name}: {prosperity:.0%} prosperity, stock {stock}")
    print("\nAverage prosperity")
    for name, history in scores.items():
        print(f"  {name}: {mean(history):.1%}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--turns", type=int, default=TURNS)
    args = parser.parse_args()
    if args.turns < 1:
        parser.error("--turns must be positive")
    try:
        run(args.turns) # enter
    except RuntimeError as error:
        parser.exit(1, f"{error}\n")
