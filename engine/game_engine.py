"""Board state and chess rules, independent of any user interface."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Iterable, TypeAlias


Position: TypeAlias = tuple[int, int]
Board: TypeAlias = list[list[str]]
EMPTY_SQUARE = "--"
BOARD_SIZE = 8
PROMOTION_PIECES = frozenset({"q", "r", "b", "n"})


@dataclass
class CastlingRights:
    """Tracks whether a colour may castle toward either board edge."""

    king_unmoved: bool = True
    left_rook_unmoved: bool = True
    right_rook_unmoved: bool = True


@dataclass
class _EngineSnapshot:
    board: Board
    current_turn: str
    en_passant_target: Position | None
    castling_rights: dict[str, CastlingRights]
    last_move: tuple[Position, Position] | None
    move_history: list[str]


class GameEngine:
    """Owns a chess position, legal move generation, and game-state rules.

    The player-selected colour is placed at the bottom of the displayed board.
    Pawns therefore move toward row 0 for the bottom side and toward row 7 for
    the opposing side. This lets the engine support either player colour
    without flipping boards in the UI or AI.
    """

    def __init__(self, bottom_color: str = "w") -> None:
        self.reset(bottom_color)

    def reset(self, bottom_color: str) -> None:
        """Create a new position with ``bottom_color`` nearest the player."""
        if bottom_color not in {"w", "b"}:
            raise ValueError("bottom_color must be 'w' or 'b'")

        self.bottom_color = bottom_color
        top_color = self.opponent_of(bottom_color)
        self.board: Board = [
            [f"{top_color}{piece}" for piece in ("r", "n", "b", "q", "k", "b", "n", "r")],
            [f"{top_color}p" for _ in range(BOARD_SIZE)],
            [EMPTY_SQUARE for _ in range(BOARD_SIZE)],
            [EMPTY_SQUARE for _ in range(BOARD_SIZE)],
            [EMPTY_SQUARE for _ in range(BOARD_SIZE)],
            [EMPTY_SQUARE for _ in range(BOARD_SIZE)],
            [f"{bottom_color}p" for _ in range(BOARD_SIZE)],
            [f"{bottom_color}{piece}" for piece in ("r", "n", "b", "q", "k", "b", "n", "r")],
        ]
        self.current_turn = "w"
        self.last_move: tuple[Position, Position] | None = None
        self.move_history: list[str] = []
        # This is the square an opposing pawn may move to for en passant.
        # It exists for exactly one opponent turn and is cleared by every move.
        self.en_passant_target: Position | None = None
        self.castling_rights = {
            "w": CastlingRights(),
            "b": CastlingRights(),
        }
        self._undo_stack: list[_EngineSnapshot] = []
        self._redo_stack: list[_EngineSnapshot] = []

    @staticmethod
    def opponent_of(color: str) -> str:
        return "b" if color == "w" else "w"

    def clone(self) -> "GameEngine":
        """Return an independent copy for move simulation by rules or AI."""
        clone = GameEngine(self.bottom_color)
        clone.board = deepcopy(self.board)
        clone.current_turn = self.current_turn
        clone.last_move = self.last_move
        clone.move_history = deepcopy(self.move_history)
        clone.en_passant_target = self.en_passant_target
        clone.castling_rights = deepcopy(self.castling_rights)
        # Simulations must not affect the real game's undo/redo history.
        clone._undo_stack = []
        clone._redo_stack = []
        return clone

    def legal_moves_from(self, start: Position) -> list[Position]:
        """Return moves that obey movement rules and keep the mover's king safe."""
        if not self._is_on_board(start):
            return []

        piece = self._piece_at(start)
        if piece == EMPTY_SQUARE:
            return []

        color = piece[0]
        legal_moves: list[Position] = []
        for destination in self._pseudo_legal_moves(start):
            if self._is_castle_move(start, destination) and not self._castle_path_is_safe(start, destination, color):
                continue

            test_engine = self.clone()
            test_engine._apply_move(start, destination)
            if not test_engine.is_in_check(color):
                legal_moves.append(destination)
        return legal_moves

    def legal_moves_for_color(self, color: str) -> list[tuple[Position, Position]]:
        """Return every legal move available to ``color`` in the current board."""
        moves: list[tuple[Position, Position]] = []
        for row in range(BOARD_SIZE):
            for column in range(BOARD_SIZE):
                start = (row, column)
                if self._piece_at(start).startswith(color):
                    moves.extend((start, destination) for destination in self.legal_moves_from(start))
        return moves

    def make_move(self, start: Position, destination: Position, promotion: str | None = None) -> bool:
        """Apply a legal move for the side to move and advance the turn.

        A pawn reaching the last rank must provide one of ``q``, ``r``, ``b``,
        or ``n``. The engine never silently promotes a player move.
        """
        if not self._is_on_board(start) or not self._is_on_board(destination):
            return False

        piece = self._piece_at(start)
        if piece == EMPTY_SQUARE or piece[0] != self.current_turn:
            return False
        if destination not in self.legal_moves_from(start):
            return False
        if self.is_promotion_move(start, destination):
            if promotion not in PROMOTION_PIECES:
                return False
        elif promotion is not None:
            return False

        snapshot = self._snapshot()
        notation = self._format_move(start, destination, promotion or "q")
        self._apply_move(start, destination, promotion or "q")
        self.last_move = (start, destination)
        self.current_turn = self.opponent_of(self.current_turn)
        if self.is_checkmate(self.current_turn):
            notation += "#"
        elif self.is_in_check(self.current_turn):
            notation += "+"
        self.move_history.append(notation)
        self._undo_stack.append(snapshot)
        self._redo_stack.clear()
        return True

    def undo_move(self) -> bool:
        """Restore the position immediately before the last applied move."""
        if not self._undo_stack:
            return False
        self._redo_stack.append(self._snapshot())
        self._restore(self._undo_stack.pop())
        return True

    def redo_move(self) -> bool:
        """Reapply the next move after an undo, if one exists."""
        if not self._redo_stack:
            return False
        self._undo_stack.append(self._snapshot())
        self._restore(self._redo_stack.pop())
        return True

    @property
    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    def is_promotion_move(self, start: Position, destination: Position) -> bool:
        """Return whether a pawn move reaches its promotion rank."""
        if not self._is_on_board(start) or not self._is_on_board(destination):
            return False
        piece = self._piece_at(start)
        if piece == EMPTY_SQUARE or piece[1] != "p":
            return False
        promotion_row = 0 if piece[0] == self.bottom_color else BOARD_SIZE - 1
        return destination[0] == promotion_row

    def is_in_check(self, color: str) -> bool:
        """Return whether ``color``'s king is attacked in the current position."""
        king_position = self.king_position(color)
        if king_position is None:
            return True
        return self.is_square_attacked(king_position, self.opponent_of(color))

    def king_position(self, color: str) -> Position | None:
        """Return the current square occupied by ``color``'s king."""
        return self._find_piece(f"{color}k")

    def is_square_attacked(self, square: Position, attacking_color: str) -> bool:
        """Check attacks directly instead of using legal moves or castling moves."""
        for row in range(BOARD_SIZE):
            for column in range(BOARD_SIZE):
                start = (row, column)
                piece = self._piece_at(start)
                if piece != EMPTY_SQUARE and piece[0] == attacking_color:
                    if square in self._attacked_squares_from(start):
                        return True
        return False

    def is_checkmate(self, color: str) -> bool:
        return self.is_in_check(color) and not self.legal_moves_for_color(color)

    def is_stalemate(self, color: str) -> bool:
        return not self.is_in_check(color) and not self.legal_moves_for_color(color)

    def game_result_for_turn(self) -> str | None:
        """Return the current turn's terminal result, if any."""
        if self.is_checkmate(self.current_turn):
            return "checkmate"
        if self.is_stalemate(self.current_turn):
            return "stalemate"
        return None

    def _pseudo_legal_moves(self, start: Position) -> list[Position]:
        piece = self._piece_at(start)
        if piece == EMPTY_SQUARE:
            return []

        piece_type = piece[1]
        if piece_type == "p":
            return self._pawn_moves(start)
        if piece_type == "n":
            return self._jump_moves(start, ((-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)))
        if piece_type == "b":
            return self._sliding_moves(start, ((-1, -1), (-1, 1), (1, -1), (1, 1)))
        if piece_type == "r":
            return self._sliding_moves(start, ((-1, 0), (1, 0), (0, -1), (0, 1)))
        if piece_type == "q":
            return self._sliding_moves(start, ((-1, -1), (-1, 1), (1, -1), (1, 1), (-1, 0), (1, 0), (0, -1), (0, 1)))
        if piece_type == "k":
            return self._king_moves(start)
        return []

    def _pawn_moves(self, start: Position) -> list[Position]:
        row, column = start
        color = self._piece_at(start)[0]
        direction = -1 if color == self.bottom_color else 1
        starting_row = 6 if direction == -1 else 1
        moves: list[Position] = []

        one_step = (row + direction, column)
        if self._is_on_board(one_step) and self._piece_at(one_step) == EMPTY_SQUARE:
            moves.append(one_step)
            two_step = (row + 2 * direction, column)
            if row == starting_row and self._is_on_board(two_step) and self._piece_at(two_step) == EMPTY_SQUARE:
                moves.append(two_step)

        for capture_column in (column - 1, column + 1):
            capture = (row + direction, capture_column)
            if not self._is_on_board(capture):
                continue
            target = self._piece_at(capture)
            if target != EMPTY_SQUARE and self._can_land_on(capture, color):
                moves.append(capture)
            elif capture == self.en_passant_target and target == EMPTY_SQUARE:
                adjacent_pawn = self._piece_at((row, capture_column))
                if adjacent_pawn == f"{self.opponent_of(color)}p":
                    moves.append(capture)
        return moves

    def _jump_moves(self, start: Position, offsets: Iterable[Position]) -> list[Position]:
        row, column = start
        color = self._piece_at(start)[0]
        moves: list[Position] = []
        for row_offset, column_offset in offsets:
            destination = (row + row_offset, column + column_offset)
            if self._is_on_board(destination) and self._can_land_on(destination, color):
                moves.append(destination)
        return moves

    def _sliding_moves(self, start: Position, directions: Iterable[Position]) -> list[Position]:
        row, column = start
        color = self._piece_at(start)[0]
        moves: list[Position] = []
        for row_step, column_step in directions:
            destination = (row + row_step, column + column_step)
            while self._is_on_board(destination):
                target = self._piece_at(destination)
                if target == EMPTY_SQUARE:
                    moves.append(destination)
                else:
                    if self._can_land_on(destination, color):
                        moves.append(destination)
                    break
                destination = (destination[0] + row_step, destination[1] + column_step)
        return moves

    def _king_moves(self, start: Position) -> list[Position]:
        moves = self._jump_moves(start, ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)))
        row, column = start
        color = self._piece_at(start)[0]
        home_row = self._home_row(color)
        rights = self.castling_rights[color]

        if start != (home_row, 4) or not rights.king_unmoved:
            return moves
        if rights.left_rook_unmoved and self._piece_at((home_row, 0)) == f"{color}r":
            if all(self._piece_at((home_row, path_column)) == EMPTY_SQUARE for path_column in (1, 2, 3)):
                moves.append((home_row, 2))
        if rights.right_rook_unmoved and self._piece_at((home_row, 7)) == f"{color}r":
            if all(self._piece_at((home_row, path_column)) == EMPTY_SQUARE for path_column in (5, 6)):
                moves.append((home_row, 6))
        return moves

    def _attacked_squares_from(self, start: Position) -> list[Position]:
        piece = self._piece_at(start)
        piece_type = piece[1]
        row, column = start

        if piece_type == "p":
            direction = -1 if piece[0] == self.bottom_color else 1
            return [
                square
                for square in ((row + direction, column - 1), (row + direction, column + 1))
                if self._is_on_board(square)
            ]
        if piece_type == "n":
            return self._attack_jump_squares(start, ((-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)))
        if piece_type == "b":
            return self._attack_sliding_squares(start, ((-1, -1), (-1, 1), (1, -1), (1, 1)))
        if piece_type == "r":
            return self._attack_sliding_squares(start, ((-1, 0), (1, 0), (0, -1), (0, 1)))
        if piece_type == "q":
            return self._attack_sliding_squares(start, ((-1, -1), (-1, 1), (1, -1), (1, 1), (-1, 0), (1, 0), (0, -1), (0, 1)))
        return self._attack_jump_squares(start, ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)))

    def _attack_jump_squares(self, start: Position, offsets: Iterable[Position]) -> list[Position]:
        row, column = start
        return [
            (row + row_offset, column + column_offset)
            for row_offset, column_offset in offsets
            if self._is_on_board((row + row_offset, column + column_offset))
        ]

    def _attack_sliding_squares(self, start: Position, directions: Iterable[Position]) -> list[Position]:
        row, column = start
        squares: list[Position] = []
        for row_step, column_step in directions:
            destination = (row + row_step, column + column_step)
            while self._is_on_board(destination):
                squares.append(destination)
                if self._piece_at(destination) != EMPTY_SQUARE:
                    break
                destination = (destination[0] + row_step, destination[1] + column_step)
        return squares

    def _castle_path_is_safe(self, start: Position, destination: Position, color: str) -> bool:
        if self.is_in_check(color):
            return False
        step = 1 if destination[1] > start[1] else -1
        transit_engine = self.clone()
        transit_engine._apply_move(start, (start[0], start[1] + step))
        return not transit_engine.is_in_check(color)

    def _apply_move(self, start: Position, destination: Position, promotion: str = "q") -> None:
        """Apply an assumed-valid move without validating or changing the turn."""
        moving_piece = self._piece_at(start)
        captured_piece = self._piece_at(destination)
        self._revoke_rights_for_moved_piece(moving_piece, start)
        self._revoke_rights_for_captured_piece(captured_piece, destination)

        is_en_passant = (
            moving_piece[1] == "p"
            and destination == self.en_passant_target
            and start[1] != destination[1]
            and captured_piece == EMPTY_SQUARE
        )
        if is_en_passant:
            self.board[start[0]][destination[1]] = EMPTY_SQUARE

        if self._is_castle_move(start, destination):
            rook_column, rook_destination = (0, 3) if destination[1] == 2 else (7, 5)
            self.board[destination[0]][rook_destination] = self.board[destination[0]][rook_column]
            self.board[destination[0]][rook_column] = EMPTY_SQUARE

        promotion_row = 0 if moving_piece[0] == self.bottom_color else BOARD_SIZE - 1
        self.board[destination[0]][destination[1]] = (
            f"{moving_piece[0]}{promotion}" if moving_piece[1] == "p" and destination[0] == promotion_row else moving_piece
        )
        self.board[start[0]][start[1]] = EMPTY_SQUARE

        self.en_passant_target = None
        if moving_piece[1] == "p" and abs(start[0] - destination[0]) == 2:
            self.en_passant_target = ((start[0] + destination[0]) // 2, start[1])

    def _snapshot(self) -> _EngineSnapshot:
        return _EngineSnapshot(
            board=deepcopy(self.board),
            current_turn=self.current_turn,
            en_passant_target=self.en_passant_target,
            castling_rights=deepcopy(self.castling_rights),
            last_move=self.last_move,
            move_history=deepcopy(self.move_history),
        )

    def _restore(self, snapshot: _EngineSnapshot) -> None:
        self.board = deepcopy(snapshot.board)
        self.current_turn = snapshot.current_turn
        self.en_passant_target = snapshot.en_passant_target
        self.castling_rights = deepcopy(snapshot.castling_rights)
        self.last_move = snapshot.last_move
        self.move_history = deepcopy(snapshot.move_history)

    def _format_move(self, start: Position, destination: Position, promotion: str) -> str:
        piece = self._piece_at(start)
        target = self._piece_at(destination)
        is_capture = target != EMPTY_SQUARE or (
            piece[1] == "p" and destination == self.en_passant_target and start[1] != destination[1]
        )
        if piece[1] == "k" and abs(start[1] - destination[1]) == 2:
            return "O-O" if destination[1] > start[1] else "O-O-O"

        destination_name = self.square_name(destination)
        if piece[1] == "p":
            prefix = chr(ord("a") + start[1]) + "x" if is_capture else ""
            suffix = f"={promotion.upper()}" if self.is_promotion_move(start, destination) else ""
            return f"{prefix}{destination_name}{suffix}"
        prefix = piece[1].upper()
        return f"{prefix}{'x' if is_capture else ''}{destination_name}"

    def square_name(self, square: Position) -> str:
        """Return a coordinate using the selected board perspective."""
        row, column = square
        rank = BOARD_SIZE - row if self.bottom_color == "w" else row + 1
        return f"{chr(ord('a') + column)}{rank}"

    def _revoke_rights_for_moved_piece(self, piece: str, start: Position) -> None:
        if piece == EMPTY_SQUARE:
            return
        color, piece_type = piece
        rights = self.castling_rights[color]
        home_row = self._home_row(color)
        if piece_type == "k":
            rights.king_unmoved = False
        elif piece_type == "r" and start == (home_row, 0):
            rights.left_rook_unmoved = False
        elif piece_type == "r" and start == (home_row, 7):
            rights.right_rook_unmoved = False

    def _revoke_rights_for_captured_piece(self, piece: str, square: Position) -> None:
        if piece == EMPTY_SQUARE or piece[1] != "r":
            return
        color = piece[0]
        home_row = self._home_row(color)
        rights = self.castling_rights[color]
        if square == (home_row, 0):
            rights.left_rook_unmoved = False
        elif square == (home_row, 7):
            rights.right_rook_unmoved = False

    def _can_land_on(self, square: Position, moving_color: str) -> bool:
        target = self._piece_at(square)
        return target == EMPTY_SQUARE or (target[0] != moving_color and target[1] != "k")

    def _is_castle_move(self, start: Position, destination: Position) -> bool:
        return self._piece_at(start).endswith("k") and start[0] == destination[0] and abs(start[1] - destination[1]) == 2

    def _home_row(self, color: str) -> int:
        return 7 if color == self.bottom_color else 0

    def _find_piece(self, piece_code: str) -> Position | None:
        for row in range(BOARD_SIZE):
            for column in range(BOARD_SIZE):
                if self.board[row][column] == piece_code:
                    return (row, column)
        return None

    def _piece_at(self, square: Position) -> str:
        return self.board[square[0]][square[1]]

    @staticmethod
    def _is_on_board(square: Position) -> bool:
        return 0 <= square[0] < BOARD_SIZE and 0 <= square[1] < BOARD_SIZE
