"""DeadFish chess opponent built on the shared GameEngine move rules."""

from __future__ import annotations

from engine.game_engine import GameEngine, Position, PROMOTION_PIECES
from utils.piece_square_tables import PIECE_SQUARE_TABLES


PIECE_VALUES = {
    "p": 100,
    "n": 300,
    "b": 300,
    "r": 500,
    "q": 900,
    "k": 10_000,
}
Move = tuple[Position, Position, str | None]
PROMOTION_ORDER = ("q", "r", "b", "n")


class DeadFish:
    """Choose a legal move for one colour using the selected existing AI level."""

    def __init__(self, version: int, color: str) -> None:
        if version not in {1, 2}:
            raise ValueError("DeadFish supports versions 1 and 2")
        if color not in {"w", "b"}:
            raise ValueError("color must be 'w' or 'b'")
        self.version = version
        self.color = color

    def make_move(self, engine: GameEngine) -> bool:
        """Choose and apply one move through the engine's single move path."""
        move = self.choose_move(engine)
        return move is not None and self._apply_move(engine, move)

    def choose_move(self, engine: GameEngine) -> Move | None:
        """Return a legal move without changing ``engine``."""
        if engine.current_turn != self.color:
            return None

        candidates = self._legal_candidates(engine, self.color)
        if not candidates:
            return None

        if self.version == 1:
            return max(candidates, key=lambda move: self._score_after_move(engine, move))
        return max(candidates, key=lambda move: self._minimax_score_after_move(engine, move))

    def _score_after_move(self, engine: GameEngine, move: Move) -> int:
        simulation = engine.clone()
        self._apply_move(simulation, move)
        return self._evaluate_board(simulation)

    def _minimax_score_after_move(self, engine: GameEngine, move: Move) -> int:
        simulation = engine.clone()
        self._apply_move(simulation, move)
        # Version 2 keeps the original one-reply search depth, now using legal moves.
        return self._minimax(simulation, depth=1, maximizing=False, alpha=-float("inf"), beta=float("inf"))

    def _minimax(self, engine: GameEngine, depth: int, maximizing: bool, alpha: float, beta: float) -> int:
        if depth == 0 or engine.game_result_for_turn() is not None:
            return self._evaluate_board(engine)

        moves = self._legal_candidates(engine, engine.current_turn)
        if maximizing:
            best_score = -float("inf")
            for move in moves:
                simulation = engine.clone()
                self._apply_move(simulation, move)
                best_score = max(best_score, self._minimax(simulation, depth - 1, False, alpha, beta))
                alpha = max(alpha, best_score)
                if beta <= alpha:
                    break
            return int(best_score)

        best_score = float("inf")
        for move in moves:
            simulation = engine.clone()
            self._apply_move(simulation, move)
            best_score = min(best_score, self._minimax(simulation, depth - 1, True, alpha, beta))
            beta = min(beta, best_score)
            if beta <= alpha:
                break
        return int(best_score)

    def _evaluate_board(self, engine: GameEngine) -> int:
        score = 0
        for row, board_row in enumerate(engine.board):
            for column, piece in enumerate(board_row):
                if piece == "--":
                    continue
                piece_score = PIECE_VALUES[piece[1]] + self._position_score(engine, piece, row, column)
                score += piece_score if piece[0] == self.color else -piece_score
        return score

    @staticmethod
    def _apply_move(engine: GameEngine, move: Move) -> bool:
        """Apply the explicitly selected promotion piece, if any."""
        start, destination, promotion = move
        return engine.make_move(start, destination, promotion=promotion)

    @staticmethod
    def _legal_candidates(engine: GameEngine, color: str) -> list[Move]:
        """Expand promotion moves so the AI can choose any legal piece."""
        candidates: list[Move] = []
        for start, destination in engine.legal_moves_for_color(color):
            if engine.is_promotion_move(start, destination):
                candidates.extend((start, destination, piece) for piece in PROMOTION_ORDER if piece in PROMOTION_PIECES)
            else:
                candidates.append((start, destination, None))
        return candidates

    @staticmethod
    def _position_score(engine: GameEngine, piece: str, row: int, column: int) -> int:
        """Read each side's table from its own side of the board."""
        table_row = row if piece[0] == engine.bottom_color else 7 - row
        return PIECE_SQUARE_TABLES[piece[1]][table_row][column]
