# How one turn runs in Catanatron

Read against Catanatron `main` at commit `ecf9311` (Sep 8 2026). Paths are relative to `catanatron/catanatron/` in the repo.

## The four pieces

| Piece | Where | What it does |
|---|---|---|
| `Game` | `game.py` | Thin wrapper. Holds `state` and `playable_actions`, runs the loop. |
| `State` | `state.py` | All the data: board, every player's cards and VPs, bank, dev deck, whose turn, and which "prompt" we are in. |
| `generate_playable_actions(state)` | `models/actions.py` | Move generation. Looks at `state.current_prompt` and returns the list of legal `Action`s for whoever must decide now. |
| `apply_action(state, action)` | `apply_action.py` | The only thing that changes state. A big `if/elif` on `action.action_type` that calls one `apply_*` handler. |

A bot is a `Player` subclass (`models/player.py`) with one method: `decide(game, playable_actions) -> Action`. It must return one of the actions it was given (the only exception is `OFFER_TRADE`, see below).

An `Action` is a namedtuple `(color, action_type, value)`. The shape of `value` depends on the type and is documented next to each `ActionType` in `models/enums.py` (e.g. `BUILD_SETTLEMENT` value is a node id, `MOVE_ROBBER` value is `(tile_coordinate, color_to_steal_from_or_None)`).

## The loop

```
Game.play()
  while nobody has 10 VP and num_turns < 1000:      # TURNS_LIMIT
      Game.play_tick()
          player = state.current_player()
          action = player.decide(game, game.playable_actions)
          Game.execute(action)
              is_valid_action(...)                   # must be in playable_actions
              apply_action(state, action)            # mutates state, logs ActionRecord
              game.playable_actions = generate_playable_actions(state)
```

So one "tick" is one decision by one player. A full turn is many ticks. `winning_color()` checks `P{i}_ACTUAL_VICTORY_POINTS >= vps_to_win` (VP cards count here even though others can't see them).

Two indices in `State` matter: `current_turn_index` (whose turn it is) and `current_player_index` (who must decide right now). They differ during discards and trade responses.

`state.current_prompt` (an `ActionPrompt`) is the "mode" that decides which actions get generated: `BUILD_INITIAL_SETTLEMENT`, `BUILD_INITIAL_ROAD`, `PLAY_TURN`, `DISCARD`, `MOVE_ROBBER`, `DECIDE_TRADE`, `DECIDE_ACCEPTEES`.

## Setup phase (before turn 1)

`state.is_initial_build_phase = True`, prompt alternates `BUILD_INITIAL_SETTLEMENT` → `BUILD_INITIAL_ROAD`.
- `apply_build_settlement` places it free; on your second settlement you get one card from each adjacent tile.
- `apply_build_road` counts settlements on the board to snake the order: 1-2-3-4, then 4-3-2-1 (`advance_turn(state, -1)` on the way back). After the last road, `is_initial_build_phase = False` and the prompt becomes `PLAY_TURN`.

## One normal turn, step by step

### 1. Start of turn (prompt `PLAY_TURN`, not yet rolled)
`generate_playable_actions` offers `ROLL`, plus any dev card you are allowed to play (`player_can_play_dev`: not already played one this turn, and you owned it at the start of the turn). So a knight can be played before rolling.

### 2. Roll — `apply_roll`
- Sets `HAS_ROLLED`, rolls two dice with `state.random`.
- Not a 7: `yield_resources(board, bank, number)` pays every player with a settlement (1) or city (2) next to a tile with that number, skipping the robber tile. If the bank can't pay everyone for a resource, nobody gets it. Prompt stays `PLAY_TURN`.
- A 7: everyone with more than `discard_limit` (7) cards must discard half (`discard_counts`). If anyone must discard → prompt `DISCARD`, `current_player_index` jumps to the first discarder. Otherwise → prompt `MOVE_ROBBER`.

### 3. Discards (only after a 7) — `apply_discard`
Each `DISCARD_RESOURCE` action throws away one card. The same player keeps deciding until their count hits 0, then the next discarder, then control returns to `current_turn_index` with prompt `MOVE_ROBBER`.

### 4. Robber — `apply_move_robber`
`robber_possibilities` lists every land tile except the current one, once per opponent you could steal from there (or once with `None` if nobody to steal from). The handler moves `board.robber_coordinate` and steals one random card (`player_deck_random_select`). Prompt goes back to `PLAY_TURN`.

### 5. Main phase (rolled, prompt `PLAY_TURN`)
The generated list now contains `END_TURN`, and every affordable build/buy/trade:
- `BUILD_ROAD` — `apply_build_road`: pays, places, then `maintain_longest_road` updates who holds Longest Road (+2 VP).
- `BUILD_SETTLEMENT` — `apply_build_settlement` (non-initial branch): pays into the bank; building can also cut an opponent's road, so Longest Road is rechecked.
- `BUILD_CITY` — `apply_build_city`: upgrades a settlement.
- `BUY_DEVELOPMENT_CARD` — `apply_buy_development_card`: pops the top of the shuffled `development_listdeck`. A card bought this turn can't be played until next turn (the `*_OWNED_AT_START` flags are refreshed in `player_clean_turn` at end of turn).
- `MARITIME_TRADE` — `apply_maritime_trade`: bank trade. Value is a 5-tuple, the first four are what you give (padded with `None`), the last is what you get. Rates come from `board.get_player_port_resources` (4:1 default, 3:1 with a generic port, 2:1 with a matching port).
- Dev card plays:
  - `PLAY_KNIGHT_CARD` → prompt `MOVE_ROBBER` (same as step 4), and Largest Army is updated.
  - `PLAY_YEAR_OF_PLENTY` (value = two resources) → take them from the bank.
  - `PLAY_MONOPOLY` (value = resource) → take all of that resource from every opponent.
  - `PLAY_ROAD_BUILDING` → `is_road_building = True`, `free_roads_available = 2`; the next generated actions are only free roads until both are placed.

Each of these is a separate tick: the bot is called again after every action, with a freshly generated list, until it picks `END_TURN`.

### 6. Player-to-player trade (optional)
`OFFER_TRADE` is never in `playable_actions`; a bot may return one anyway on its own turn after rolling (`is_valid_action` checks it). Value is a 10-tuple: 5 offered counts then 5 asked counts. Then:
- `apply_offer_trade` → prompt `DECIDE_TRADE`, each other player in turn returns `ACCEPT_TRADE` or `REJECT_TRADE`.
- If someone accepted → prompt `DECIDE_ACCEPTEES`, the offerer returns `CONFIRM_TRADE` (with the partner's color) or `CANCEL_TRADE`.
- `RandomPlayer` never offers, so in games vs random bots this path never runs.

### 7. End turn — `apply_end_turn`
`player_clean_turn` resets `HAS_ROLLED` and `HAS_PLAYED_DEVELOPMENT_CARD_IN_TURN` and marks dev cards now in hand as playable next turn. `advance_turn` moves both indices to the next seat and increments `num_turns`. Prompt `PLAY_TURN` for the next player.

## Useful things to read from inside `decide`

```python
state = game.state
state.board.map.node_production[node_id]       # Counter({"WHEAT": 0.139, ...}) per spot
state.board.map.land_tiles[coord]               # tile: .resource, .number, .nodes
state.board.buildings[node_id]                  # (color, "SETTLEMENT" or "CITY")
state.board.robber_coordinate
state.board.buildable_node_ids(color)           # spots you could settle on via your roads
state.buildings_by_color[color]["SETTLEMENT"]   # your node ids
from catanatron.state_functions import get_player_freqdeck, get_actual_victory_points, player_key
get_player_freqdeck(state, color)               # [wood, brick, sheep, wheat, ore]
state.player_state[f"{player_key(state, color)}_VICTORY_POINTS"]   # visible VP
```

Note that `state` shows everything, including opponents' hands and VP cards. A fair bot should only use what a real player could see or track.

`game.copy()` gives a copy you can apply actions to without changing the real game, which is how the built-in search bots (`F`, `AB`, `G`) look ahead.
