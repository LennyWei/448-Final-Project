# Kingdoms — a council of three trading partners

Can self-interested kingdoms use conversation to improve prosperity when each knows only its own economy? The first milestone is to watch one local simulation and judge the bargaining yourself.

Run `python main.py` for five turns, or `python main.py --turns 2` for a short council. Use Python 3.10 or newer and a running local Ollama server with `LiquidAI/lfm2.5-1.2b-instruct` installed. The Python code uses the standard library.

On Windows, create a local environment with `python -m venv venv` on first setup. Run `.\venv\Scripts\python.exe main.py` to use it directly.

## The economy

Edit the three rows at the top of `main.py` to change production, needs and starting stocks. The tuple order is food, wood, iron. Each kingdom produces several goods every turn, has different needs, and keeps its leftovers.

## What a kingdom knows

Each diplomat sees its own stock after production, production rate, needs, the names of its neighbors, and the conversation so far. It remembers the last two councils and its own prosperity in those turns. A neighbor can ask for iron, signal abundance, or keep quiet. Its actual balances are private. The terminal shows the human observer the balances after consumption.

## One council turn

1. **Opening negotiation.** Each kingdom gets one pass to address the council or several neighbors, and may attach multiple offers. Everyone starts with the same empty board for this turn.
2. **Counteroffers.** Everyone sees the complete opening pool. In one pass a kingdom can answer several remarks, accept one offer, counter another, and decline a third. Each decision references its offer ID.
3. **Final answers.** Only recipients of counters speak here. They may accept or decline. An unanswered offer expires. Replies within each phase are collected before publication.
4. **Settle and consume.** Python processes agreed trades in a seeded shuffle. A pair can complete several trades per turn. Both sides must be able to pay their whole bundle before any goods move. Each kingdom then consumes up to its need for each good. Prosperity averages the fraction fulfilled for each needed resource. Meeting all food needs, half the wood needs and none of the iron needs gives 50%.

Each offer or counter can bundle several goods on either side, such as 3 wood and 1 iron for 5 food.

`diplomat.py` holds the prompts and local model call. The same model plays each role with a separate view. It chooses the words, partners, prices and decisions. A small structured action accompanies its public speech so Python can apply the exact accepted terms. A verbal promise alone moves no goods.

Python submits the eligible kingdoms' requests concurrently using a frozen transcript. It publishes a phase only when all its replies are ready. Terminal order is for readability. Each addressed remark is public, so other kingdoms can follow the conversation in the next phase.

## Later

After playing with the conversation, decide whether to compare it with no trade, a simple trading rule, or a centralized allocator. The original research ideas include comparing paired scenarios and tracking welfare, the least prosperous kingdom, and the cost of inference.


# Personal todos
- [x] add emojis for resources
- [x] better council talking cli
- add random events (resource shortages) that all agents are privy to (see if they will help out someone in crisis)
- add a curve for how much weight agents give a certain supply (they would trade more if iron was at a dangerous level)
    - maybe different kingdoms can have different wants, like we introduce multiple scoring systems and see what happens if we give the agents a kingdom personality. (dwarfs for ex.)
- add an incentive to be greedy (you get over 100% prosperity if you have over a certain amount in 1 or 3 resources idk)
    - just to see if selfishness coudl come up

- i also want to promote more foresight. they just hoard their good material and trade whenever they need food or whatever, when its very low:
after 20 episodes:
After consumption
  Alder: 67% prosperity, stock {'food': 39, 'wood': 17, 'iron': 0}
  Blurgon: 100% prosperity, stock {'food': 9, 'wood': 31, 'iron': 1}
  Caneworth: 100% prosperity, stock {'food': 0, 'wood': 10, 'iron': 71}

Harder ones
- infrustructure investment (more gamey, increased resource production)
- third party bandit faction that's not quite like kingdom, more like a predictable event that is a continuous threat, kingdoms could maybe invest in raids (resource cost) in order to stop it for a few turns or smth (maybe smth more interesting)
- good will, trust system, gifts, stealing
- advanced events (in 2 turns, food production will decrease 70% for 4 turns)
- promises instead of straight trading (goodwill, store promises)