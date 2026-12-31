# Catanatron setup (commands that worked)

Run on Linux, Python 3.13, on 2026-12-27, Catanatron `main` at commit `ecf9311`. The README asks for Python 3.11 or newer.

```bash
git clone https://github.com/bcollazo/catanatron.git
cd catanatron
python3 -m venv venv
source venv/bin/activate          # Windows: .\venv\Scripts\Activate.ps1
pip install -e .
```

Check it works, then simulate two games of 4 random bots:

```bash
catanatron-play --help-players                 # list built-in bots (R, W, F, G, AB, ...)
catanatron-play --players=R,R,R,R --num=2
```

Run the starter bot (put `pip_bot.py` in your current folder):

```bash
catanatron-play --bot ./pip_bot.py --players PipBot,R,R,R --num 500   # 1 vs 3 random
catanatron-play --bot ./pip_bot.py --players PipBot,R --num 500       # 1v1 vs random
catanatron-play --bot ./pip_bot.py --players PipBot,F --num 200       # vs built-in heuristic bot
```

`--bot` loads the class from the file and registers it under its class name, so if you rename the class, use the new name in `--players`. If the tables come out squashed, widen the terminal or prefix the command with `COLUMNS=160`.

From Python instead of the CLI:

```python
from catanatron import Game, RandomPlayer, Color
from pip_bot import PipBot

players = [PipBot(Color.RED), RandomPlayer(Color.BLUE), RandomPlayer(Color.WHITE), RandomPlayer(Color.ORANGE)]
print(Game(players).play())   # winning Color, or None if it hit the 1000-turn limit
```

Optional extras from the README: `pip install -e ".[web,gym,dev]"`, and `docker compose up` in the repo root for a web UI at localhost:3000 where you can watch or play against bots (needs Docker).
