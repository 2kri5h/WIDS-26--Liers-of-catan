"""
PipBot: a simple, readable heuristic Catan bot for Catanatron (WiDS 2026, Week 0).

This is a STARTING POINT. It is deliberately simple so you can read it in one go,
change it, and make it your own. Every decision is a small rule you can tweak.

Core idea: "pips" = how often a spot produces. A tile numbered 6 or 8 has 5 pips
(5/36 chance per roll), 5 or 9 has 4, 4 or 10 has 3, 3 or 11 has 2, 2 or 12 has 1.
Catanatron gives us this directly as a probability per node:
    game.state.board.map.node_production[node_id] -> Counter({"WHEAT": 0.139, ...})

Priority each turn (after rolling):
    city > settlement > road (only if no settlement spot is reachable) > dev card
    > a bank trade that unlocks one of those > end turn

Run it (from the folder that holds this file):
    catanatron-play --bot ./pip_bot.py --players PipBot,R,R,R --num 200
"""

from catanatron import Player
from catanatron.models.enums import ActionType, RESOURCES
from catanatron.models.map import number_probability
from catanatron.state_functions import (
    get_player_freqdeck,
    get_actual_victory_points,
    player_key,
)

# What each build costs, in RESOURCES order: [WOOD, BRICK, SHEEP, WHEAT, ORE]
COSTS = {
    "CITY": [0, 0, 0, 2, 3],
    "SETTLEMENT": [1, 1, 1, 1, 0],
    "ROAD": [1, 1, 0, 0, 0],
    "DEV": [0, 0, 1, 1, 1],
}


def node_value(game, node_id):
    """Total production of a spot (sum of probabilities of its 1-3 tiles)."""
    production = game.state.board.map.node_production.get(node_id, {})
    return sum(production.values())


def node_value_with_variety(game, node_id):
    """Production plus a small bonus for touching different resources."""
    production = game.state.board.map.node_production.get(node_id, {})
    return sum(production.values()) + 0.02 * len(production)


class PipBot(Player):
    """Heuristic bot: builds on high-pip spots, prefers cities, blocks the leader."""

    def decide(self, game, playable_actions):
        # Group the legal actions by type so each rule below can look them up.
        by_type = {}
        for action in playable_actions:
            by_type.setdefault(action.action_type, []).append(action)

        state = game.state

        # ---- Setup phase: first two settlements and roads ----
        if state.is_initial_build_phase:
            if ActionType.BUILD_SETTLEMENT in by_type:
                return max(
                    by_type[ActionType.BUILD_SETTLEMENT],
                    key=lambda a: node_value_with_variety(game, a.value),
                )
            if ActionType.BUILD_ROAD in by_type:
                return max(by_type[ActionType.BUILD_ROAD], key=lambda a: self.road_score(game, a))

        # ---- Out-of-turn or forced decisions ----
        if ActionType.DISCARD_RESOURCE in by_type:
            # Throw away whatever we hold most of.
            hand = get_player_freqdeck(state, self.color)
            return max(
                by_type[ActionType.DISCARD_RESOURCE],
                key=lambda a: hand[RESOURCES.index(a.value)],
            )
        if ActionType.MOVE_ROBBER in by_type:
            return max(by_type[ActionType.MOVE_ROBBER], key=lambda a: self.robber_score(game, a))
        if ActionType.REJECT_TRADE in by_type:
            return by_type[ActionType.REJECT_TRADE][0]  # never accept player trades (yet)
        if ActionType.CANCEL_TRADE in by_type:
            return by_type[ActionType.CANCEL_TRADE][0]

        # ---- Before rolling ----
        if ActionType.ROLL in by_type:
            # Play a knight first if the robber is sitting on one of our tiles.
            if ActionType.PLAY_KNIGHT_CARD in by_type and self.robber_blocks_me(game):
                return by_type[ActionType.PLAY_KNIGHT_CARD][0]
            return by_type[ActionType.ROLL][0]

        # ---- Free roads from the Road Building card ----
        if state.is_road_building and ActionType.BUILD_ROAD in by_type:
            return max(by_type[ActionType.BUILD_ROAD], key=lambda a: self.road_score(game, a))

        # ---- Main turn, after rolling: build in priority order ----
        if ActionType.BUILD_CITY in by_type:
            return max(by_type[ActionType.BUILD_CITY], key=lambda a: node_value(game, a.value))

        if ActionType.BUILD_SETTLEMENT in by_type:
            return max(
                by_type[ActionType.BUILD_SETTLEMENT],
                key=lambda a: node_value_with_variety(game, a.value),
            )

        # Only build roads when there is nowhere reachable to settle.
        reachable_spots = state.board.buildable_node_ids(self.color)
        if ActionType.BUILD_ROAD in by_type and not reachable_spots and self.settlements_left(game) > 0:
            return max(by_type[ActionType.BUILD_ROAD], key=lambda a: self.road_score(game, a))

        # Dev cards: play them when they help, buy them when we can't build.
        if ActionType.PLAY_KNIGHT_CARD in by_type:
            return by_type[ActionType.PLAY_KNIGHT_CARD][0]
        if ActionType.PLAY_YEAR_OF_PLENTY in by_type:
            target = self.target_build(game)
            return max(
                by_type[ActionType.PLAY_YEAR_OF_PLENTY],
                key=lambda a: self.missing_after_gain(game, target, list(a.value)) * -1,
            )
        if ActionType.PLAY_MONOPOLY in by_type:
            return max(by_type[ActionType.PLAY_MONOPOLY], key=lambda a: self.cards_opponents_hold(game, a.value))
        if ActionType.PLAY_ROAD_BUILDING in by_type and not reachable_spots:
            return by_type[ActionType.PLAY_ROAD_BUILDING][0]

        if ActionType.BUY_DEVELOPMENT_CARD in by_type:
            return by_type[ActionType.BUY_DEVELOPMENT_CARD][0]

        # Bank trade: only if it gets us closer to the build we're saving for.
        if ActionType.MARITIME_TRADE in by_type:
            trade = self.best_trade(game, by_type[ActionType.MARITIME_TRADE])
            if trade is not None:
                return trade

        if ActionType.END_TURN in by_type:
            return by_type[ActionType.END_TURN][0]

        # Fallback (should rarely happen): take the first legal action.
        return playable_actions[0]

    # ------------------------------------------------------------------
    # Helper scores. Changing these is the easiest way to change the bot.
    # ------------------------------------------------------------------

    def road_score(self, game, action):
        """A road is worth the best open spot at either of its two ends."""
        board = game.state.board
        best = 0.0
        for node_id in action.value:
            if node_id in board.board_buildable_ids:
                best = max(best, node_value(game, node_id))
        return best

    def robber_score(self, game, action):
        """Hurt opponents (most of all the leader), never ourselves."""
        coordinate, victim = action.value
        state = game.state
        tile = state.board.map.land_tiles[coordinate]
        pips = 0.0
        if tile.resource is not None:
            pips = number_probability(tile.number)

        score = 0.0
        for node_id in tile.nodes.values():
            building = state.board.buildings.get(node_id)
            if building is None:
                continue
            color, kind = building
            weight = 2 if kind == "CITY" else 1
            if color == self.color:
                score -= 10 * weight * pips  # never block ourselves
            else:
                vp = get_actual_victory_points(state, color)
                score += weight * pips * (1 + vp / 10)
        if victim is not None:
            score += 0.01 * get_actual_victory_points(state, victim)  # steal from the leader
        return score

    def robber_blocks_me(self, game):
        state = game.state
        tile = state.board.map.land_tiles[state.board.robber_coordinate]
        for node_id in tile.nodes.values():
            building = state.board.buildings.get(node_id)
            if building is not None and building[0] == self.color:
                return True
        return False

    def settlements_left(self, game):
        key = player_key(game.state, self.color)
        return game.state.player_state[f"{key}_SETTLEMENTS_AVAILABLE"]

    def target_build(self, game):
        """What are we saving for? City if we have a settlement to upgrade,
        otherwise a settlement if a spot is reachable, otherwise a dev card."""
        state = game.state
        key = player_key(state, self.color)
        has_settlement = len(state.buildings_by_color[self.color]["SETTLEMENT"]) > 0
        if has_settlement and state.player_state[f"{key}_CITIES_AVAILABLE"] > 0:
            return "CITY"
        if state.board.buildable_node_ids(self.color):
            return "SETTLEMENT"
        return "DEV"

    def missing_after_gain(self, game, target, gained):
        """How many cards we would still be short of `target` after gaining `gained`."""
        hand = list(get_player_freqdeck(game.state, self.color))
        for resource in gained:
            hand[RESOURCES.index(resource)] += 1
        return sum(max(0, need - have) for need, have in zip(COSTS[target], hand))

    def cards_opponents_hold(self, game, resource):
        # Note: Catanatron lets us read opponents' hands. A real player can only
        # estimate this by tracking rolls, so treat this as a shortcut.
        state = game.state
        total = 0
        for color in state.colors:
            if color != self.color:
                total += state.player_state[f"{player_key(state, color)}_{resource}_IN_HAND"]
        return total

    def best_trade(self, game, trades):
        """Pick a 4:1 / 3:1 / 2:1 bank trade that lowers what we're missing for the
        target build, without giving away cards that target needs."""
        target = self.target_build(game)
        cost = COSTS[target]
        hand = get_player_freqdeck(game.state, self.color)
        before = self.missing_after_gain(game, target, [])
        best, best_missing = None, before
        for trade in trades:
            given = [r for r in trade.value[:-1] if r is not None]
            asked = trade.value[-1]
            given_resource = given[0]
            spare = hand[RESOURCES.index(given_resource)] - cost[RESOURCES.index(given_resource)]
            if spare < len(given):
                continue  # would eat into cards we need
            missing = self.missing_after_gain(game, target, [asked])
            if missing < best_missing:
                best, best_missing = trade, missing
        return best
