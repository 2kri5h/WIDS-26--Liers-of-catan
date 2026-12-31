# WiDS 2026 Liers of Catan: Week 0

| File | What it is |
|---|---|
| `setup.md` | Exact install and run commands that worked |
| `turn_walkthrough.md` | How one turn flows through `Game`, `State`, `generate_playable_actions`, `decide()` and `apply_action`, with file and function names |
| `pip_bot.py` | PipBot, a short, commented heuristic bot (a `Player` subclass) |
| `results.txt` | Win rates from the runs, with the commands used |
| `catan_rules_cheatsheet.md` | One-page rules summary |

## Week 0 checklist
- [ ] Play 2-3 games yourself (colonist.io or friends). Yours to do.
- [x] Set up Catanatron and simulate games
- [x] Read the engine and trace a turn
- [x] Bot vs random, 100+ games: PipBot won 498-500 of 500 vs 3 random bots, 500 of 500 1v1
- [ ] Make the bot your own (your mentor wants each student's bot to be their own work)

## Ideas to make PipBot yours
1. **Longest Road.** PipBot almost never takes it (avg 0.03-0.2 per game). Build roads toward the next spot even when one is already reachable, or race for Longest Road once you have 4+ connected roads.
2. **Smarter openings.** Score the setup spots by what you're missing: prefer resources your first settlement doesn't touch, value ports you'd actually use, and weigh wheat and ore higher for a city strategy.
3. **Player trades.** Return an `OFFER_TRADE` action after rolling (it's allowed even though it isn't in `playable_actions`), and accept offers that complete a build. Not useful vs random bots, but it will be vs other students' bots.
4. **Fair information.** `cards_opponents_hold` reads opponents' hands directly. Replace it with your own tracker that counts what each player gained from rolls, using the `step()` hook on `Player` to watch every action.
5. **Tune and test.** Turn the priorities into numbers (e.g. city vs dev card) and run `PipBot,F` matches to see which settings win more than the ~50% it gets now.
