# Kingdoms — a council of three trading partners

Can self-interested kingdoms use conversation to improve prosperity when each knows only its own economy? The first milestone is to watch one local simulation and judge the bargaining yourself.

Run `python main.py` for five turns, or `python main.py --turns 2` for a short council. Use Python 3.10 or newer and a running local Ollama server with `LiquidAI/lfm2.5-1.2b-instruct` installed. The Python code uses the standard library.

## The economy

Edit the three rows at the top of `main.py` to change production, needs and starting stocks. The tuple order is food, wood, iron. Each kingdom produces several goods every turn, has different needs, and keeps its leftovers.

## What a kingdom knows

Each diplomat sees its own stock after production, production rate, needs, the names of its neighbors, and the conversation so far. It remembers the last two councils and its own prosperity in those turns. A neighbor can ask for iron, signal abundance, or keep quiet. Its actual balances are private. The terminal shows the human observer the balances after consumption.

## One council turn

1. **Opening negotiation.** Each kingdom speaks. It can attach one offer to swap a quantity of one resource for a quantity of another with a named partner, or simply speak.
2. **Counteroffers.** Everyone sees the opening pool and can talk back. A recipient can accept, decline, or replace an offer with revised terms.
3. **Final answers.** Only recipients of counters speak here. They may accept or decline. An unanswered offer expires. Replies within each phase are collected before publication.
4. **Settle and consume.** Python processes agreed trades in a seeded shuffle. Both sides must still have the goods. Each kingdom then consumes up to its need for each good. Prosperity averages the fraction fulfilled for each needed resource. Meeting all food needs, half the wood needs and none of the iron needs gives 50%.

`diplomat.py` holds the prompts and local model call. The same model plays each role with a separate view. It chooses the words, partners, prices and decisions. A small structured action accompanies its public speech so Python can apply the exact accepted terms. A verbal promise alone moves no goods.

## Later

After playing with the conversation, decide whether to compare it with no trade, a simple trading rule, or a centralized allocator. The original research ideas include comparing paired scenarios and tracking welfare, the least prosperous kingdom, and the cost of inference.
