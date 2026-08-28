"""PyGame screens and input handling; chess rules stay in ``engine``."""

from __future__ import annotations

import math
from pathlib import Path
import webbrowser

import pygame

from ai.deadfish import DeadFish
from engine.game_engine import BOARD_SIZE, EMPTY_SQUARE, GameEngine, Position, PROMOTION_PIECES
from utils.piece_square_tables import PIECE_SQUARE_TABLES


WINDOW_SIZE = (1000, 600)
SQUARE_SIZE = 75
BUTTON_SIZE = (250, 60)
BOARD_ORIGIN = (40, 0)
SIDE_PANEL_RECT = pygame.Rect(680, 35, 285, 530)
PROJECT_ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIRECTORY = PROJECT_ROOT / "assets"

DARK_GRAY = (30, 30, 30)
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
BLUE = (0, 102, 204)
GREEN = (0, 255, 0)
BOARD_LIGHT = (226, 232, 240)
BOARD_DARK = (71, 85, 105)
PANEL_BACKGROUND = (24, 31, 43)
PANEL_BORDER = (51, 65, 85)
MOVE_HINT = (45, 190, 150)
CAPTURE_HINT = (239, 132, 102)
SELECTED_SQUARE = (67, 183, 163)
CHECK_SQUARE = (219, 76, 84)
LAST_MOVE_SQUARE = (244, 190, 80)
HOVER_SQUARE = (255, 255, 255)
PROMOTION_PANEL = (24, 31, 43)
CONTROL_DISABLED = (71, 85, 105)


class PygameChessApp:
    """Owns visual state and forwards user actions to ``GameEngine``."""

    def __init__(self) -> None:
        pygame.init()
        self.screen = pygame.display.set_mode(WINDOW_SIZE)
        pygame.display.set_caption("DeadFish")
        self.clock = pygame.time.Clock()
        self.title_font = pygame.font.Font(None, 90)
        self.button_font = pygame.font.Font(None, 48)
        self.info_font = pygame.font.Font(None, 50)
        self.small_font = pygame.font.Font(None, 26)
        self.control_font = pygame.font.Font(None, 24)
        self.images = self._load_piece_images()

        self.running = True
        self.current_screen = "main_menu"
        self.player_color = "w"
        self.ai_version = 1
        self.piece_map_index = 0
        self.selected_square: Position | None = None
        self.available_moves: list[Position] = []
        self.pending_promotion: tuple[Position, Position] | None = None
        self.engine: GameEngine | None = None
        self.ai: DeadFish | None = None
        self.result_message = ""

    def run(self) -> None:
        """Run the application loop, reading the PyGame event queue once per frame."""
        try:
            while self.running:
                events = pygame.event.get()
                self._handle_events(events)
                self._update_game_state()
                self._draw_current_screen()
                pygame.display.flip()
                self.clock.tick(60)
        finally:
            pygame.quit()

    def _handle_events(self, events: list[pygame.event.Event]) -> None:
        for event in events:
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self._handle_click(event.pos)

    def _handle_click(self, position: tuple[int, int]) -> None:
        if self.current_screen == "main_menu":
            self._handle_main_menu_click(position)
        elif self.current_screen == "play_setup":
            self._handle_play_setup_click(position)
        elif self.current_screen == "instructions":
            self._handle_instructions_click(position)
        elif self.current_screen == "piece_maps":
            self._handle_piece_map_click(position)
        elif self.current_screen == "game":
            self._handle_game_click(position)
        elif self.current_screen == "result":
            self._handle_result_click(position)

    def _handle_main_menu_click(self, position: tuple[int, int]) -> None:
        if self._button_rect(375, 250).collidepoint(position):
            self.current_screen = "play_setup"
        elif self._button_rect(375, 350).collidepoint(position):
            self.current_screen = "instructions"
        elif self._button_rect(375, 450).collidepoint(position):
            webbrowser.open("https://github.com/LazyyVenom/Chess")

    def _handle_play_setup_click(self, position: tuple[int, int]) -> None:
        if self._back_button_rect().collidepoint(position):
            self.current_screen = "main_menu"
        elif pygame.Rect(380, 250, 100, 100).collidepoint(position):
            self.player_color = "w"
        elif pygame.Rect(520, 250, 100, 100).collidepoint(position):
            self.player_color = "b"
        elif pygame.Rect(370, 420, 30, 40).collidepoint(position):
            self.ai_version = 2 if self.ai_version == 1 else 1
        elif pygame.Rect(600, 420, 30, 40).collidepoint(position):
            self.ai_version = 2 if self.ai_version == 1 else 1
        elif self._button_rect(730, 520).collidepoint(position):
            self._start_game()

    def _handle_instructions_click(self, position: tuple[int, int]) -> None:
        if self._back_button_rect().collidepoint(position):
            self.current_screen = "main_menu"
        elif self._button_rect(375, 450).collidepoint(position):
            self.current_screen = "piece_maps"

    def _handle_piece_map_click(self, position: tuple[int, int]) -> None:
        if self._back_button_rect().collidepoint(position):
            self.current_screen = "instructions"
        elif pygame.Rect(370, 180, 30, 40).collidepoint(position):
            self.piece_map_index = (self.piece_map_index - 1) % len(PIECE_SQUARE_TABLES)
        elif pygame.Rect(600, 180, 30, 40).collidepoint(position):
            self.piece_map_index = (self.piece_map_index + 1) % len(PIECE_SQUARE_TABLES)

    def _handle_game_click(self, position: tuple[int, int]) -> None:
        if self.engine is None:
            return
        if self._handle_game_control_click(position):
            return
        if self.engine.current_turn != self.player_color:
            return
        if self.pending_promotion is not None:
            self._handle_promotion_click(position)
            return
        clicked_square = self._screen_to_square(position)
        if clicked_square is None:
            return

        if self.selected_square is not None and clicked_square in self.available_moves:
            if self.engine.is_promotion_move(self.selected_square, clicked_square):
                self.pending_promotion = (self.selected_square, clicked_square)
                self.available_moves = []
            elif self.engine.make_move(self.selected_square, clicked_square):
                self._clear_selection()
            return

        piece = self.engine.board[clicked_square[0]][clicked_square[1]]
        if piece != EMPTY_SQUARE and piece[0] == self.player_color:
            self.selected_square = clicked_square
            self.available_moves = self.engine.legal_moves_from(clicked_square)
        else:
            self._clear_selection()

    def _handle_result_click(self, position: tuple[int, int]) -> None:
        if self._back_button_rect().collidepoint(position):
            self.current_screen = "main_menu"
        elif self._button_rect(375, 390).collidepoint(position):
            self._start_game()

    def _handle_game_control_click(self, position: tuple[int, int]) -> bool:
        if self._restart_button_rect().collidepoint(position):
            self._start_game()
            return True
        if self.engine is None:
            return False
        if self._undo_button_rect().collidepoint(position):
            if self._undo_for_player():
                self._clear_selection()
            return True
        if self._redo_button_rect().collidepoint(position):
            if self._redo_for_player():
                self._clear_selection()
            return True
        return False

    def _undo_for_player(self) -> bool:
        """Undo through the latest AI move so the player gets the next turn."""
        if self.engine is None or not self.engine.can_undo:
            return False
        changed = self.engine.undo_move()
        while self.engine.current_turn != self.player_color and self.engine.can_undo:
            changed = self.engine.undo_move() or changed
        return changed

    def _redo_for_player(self) -> bool:
        """Redo moves until the restored position returns to the player."""
        if self.engine is None or not self.engine.can_redo:
            return False
        changed = self.engine.redo_move()
        while self.engine.current_turn != self.player_color and self.engine.can_redo:
            changed = self.engine.redo_move() or changed
        return changed

    def _handle_promotion_click(self, position: tuple[int, int]) -> None:
        pending_promotion = self.pending_promotion
        if pending_promotion is None:
            return
        for piece, rectangle in self._promotion_option_rects().items():
            if rectangle.collidepoint(position):
                start, destination = pending_promotion
                if self.engine is not None and self.engine.make_move(start, destination, promotion=piece):
                    self._clear_selection()
                return

    def _start_game(self) -> None:
        self.engine = GameEngine(self.player_color)
        self.ai = DeadFish(self.ai_version, GameEngine.opponent_of(self.player_color))
        self._clear_selection()
        self.result_message = ""
        self.current_screen = "game"

    def _update_game_state(self) -> None:
        if self.current_screen != "game" or self.engine is None or self.ai is None:
            return

        if self.pending_promotion is not None:
            return

        result = self.engine.game_result_for_turn()
        if result is not None:
            self.result_message = "Checkmate" if result == "checkmate" else "Stalemate"
            self.current_screen = "result"
            return

        if self.engine.current_turn == self.ai.color:
            self.ai.make_move(self.engine)
            self._clear_selection()

    def _draw_current_screen(self) -> None:
        self.screen.fill(DARK_GRAY)
        if self.current_screen == "main_menu":
            self._draw_main_menu()
        elif self.current_screen == "play_setup":
            self._draw_play_setup()
        elif self.current_screen == "instructions":
            self._draw_instructions()
        elif self.current_screen == "piece_maps":
            self._draw_piece_maps()
        elif self.current_screen == "game":
            self._draw_game()
        elif self.current_screen == "result":
            self._draw_result()

    def _draw_main_menu(self) -> None:
        self._draw_title("DeadFish", 150)
        self._draw_button("Play", 375, 250)
        self._draw_button("Instructions", 375, 350)
        self._draw_button("Code", 375, 450)

    def _draw_play_setup(self) -> None:
        self._draw_title("Play With", 150)
        self._draw_color_box(380, 250, "w", self.player_color == "w")
        self._draw_color_box(520, 250, "b", self.player_color == "b")
        self._draw_version_selector()
        self._draw_button("Start", 730, 520)
        self._draw_back_button()

    def _draw_instructions(self) -> None:
        self._draw_title("Instructions", 150)
        self._draw_button("Points Map", 375, 450)
        self._draw_back_button()

    def _draw_piece_maps(self) -> None:
        self._draw_title("Piece Points Map", 120)
        piece_types = tuple(PIECE_SQUARE_TABLES)
        piece_type = piece_types[self.piece_map_index]
        piece_names = {"p": "Pawn", "n": "Knight", "b": "Bishop", "r": "Rook", "q": "Queen", "k": "King"}
        self._draw_triangle(385, 200, "left")
        label = self.button_font.render(piece_names[piece_type], True, WHITE)
        self.screen.blit(label, label.get_rect(center=(500, 200)))
        self._draw_triangle(615, 200, "right")
        self._draw_piece_square_table(PIECE_SQUARE_TABLES[piece_type])
        self._draw_back_button()

    def _draw_game(self) -> None:
        if self.engine is None or self.ai is None:
            return
        self._draw_board()
        self._draw_pieces()
        self._draw_player_information()
        if self.pending_promotion is not None:
            self._draw_promotion_choice()

    def _draw_result(self) -> None:
        self._draw_title(self.result_message, 300)
        self._draw_button("Restart", 375, 390)
        self._draw_back_button()

    def _draw_board(self) -> None:
        checked_king = None
        if self.engine is not None and self.engine.is_in_check(self.engine.current_turn):
            checked_king = self.engine.king_position(self.engine.current_turn)
        hover_square = self._screen_to_square(pygame.mouse.get_pos())
        board_colors = (BOARD_LIGHT, BOARD_DARK)
        for row in range(BOARD_SIZE):
            for column in range(BOARD_SIZE):
                square = (row, column)
                rectangle = self._square_rect(square)
                pygame.draw.rect(self.screen, board_colors[(row + column) % 2], rectangle)

                if self.engine is not None and self.engine.last_move is not None and square in self.engine.last_move:
                    self._draw_square_overlay(square, LAST_MOVE_SQUARE, 85)
                if square == hover_square:
                    self._draw_square_overlay(square, HOVER_SQUARE, 38)

                if square in self.available_moves and self.engine is not None:
                    center = rectangle.center
                    if self.engine.board[row][column] == EMPTY_SQUARE:
                        pygame.draw.circle(self.screen, MOVE_HINT, center, 10)
                    else:
                        pygame.draw.circle(self.screen, CAPTURE_HINT, center, SQUARE_SIZE // 2 - 8, width=5)

                if square == self.selected_square:
                    pulse = (math.sin(pygame.time.get_ticks() / 180) + 1) / 2
                    self._draw_square_overlay(square, SELECTED_SQUARE, int(75 + pulse * 65))
                    pygame.draw.rect(self.screen, SELECTED_SQUARE, rectangle, width=4, border_radius=8)

                if square == checked_king:
                    self._draw_square_overlay(square, CHECK_SQUARE, 135)
                    pygame.draw.rect(self.screen, CHECK_SQUARE, rectangle, width=5, border_radius=8)

    def _draw_pieces(self) -> None:
        if self.engine is None:
            return
        for row, board_row in enumerate(self.engine.board):
            for column, piece in enumerate(board_row):
                if piece != EMPTY_SQUARE:
                    x = BOARD_ORIGIN[0] + column * SQUARE_SIZE
                    y = BOARD_ORIGIN[1] + row * SQUARE_SIZE
                    self.screen.blit(self.images[piece], (x, y))

    def _draw_square_overlay(self, square: Position, color: tuple[int, int, int], alpha: int) -> None:
        overlay = pygame.Surface((SQUARE_SIZE, SQUARE_SIZE), pygame.SRCALPHA)
        overlay.fill((*color, alpha))
        self.screen.blit(overlay, self._square_rect(square).topleft)

    @staticmethod
    def _square_rect(square: Position) -> pygame.Rect:
        row, column = square
        return pygame.Rect(
            BOARD_ORIGIN[0] + column * SQUARE_SIZE,
            BOARD_ORIGIN[1] + row * SQUARE_SIZE,
            SQUARE_SIZE,
            SQUARE_SIZE,
        )

    @staticmethod
    def _screen_to_square(position: tuple[int, int]) -> Position | None:
        column = (position[0] - BOARD_ORIGIN[0]) // SQUARE_SIZE
        row = (position[1] - BOARD_ORIGIN[1]) // SQUARE_SIZE
        if 0 <= row < BOARD_SIZE and 0 <= column < BOARD_SIZE:
            return (row, column)
        return None

    def _draw_player_information(self) -> None:
        if self.ai is None:
            return
        pygame.draw.rect(self.screen, PANEL_BACKGROUND, SIDE_PANEL_RECT, border_radius=16)
        pygame.draw.rect(self.screen, PANEL_BORDER, SIDE_PANEL_RECT, width=2, border_radius=16)
        ai_color = self.ai.color
        self.screen.blit(self.images[f"{ai_color}k"], (700, 65))
        self.screen.blit(self.info_font.render(f"DeadFish V{self.ai.version}", True, WHITE), (785, 105))

        if self.engine is not None:
            turn_name = "Player" if self.engine.current_turn == self.player_color else "DeadFish"
            self.screen.blit(self.info_font.render(f"Turn: {turn_name}", True, MOVE_HINT), (700, 180))
            if self.engine.is_in_check(self.engine.current_turn):
                self.screen.blit(self.info_font.render("CHECK", True, CHECK_SQUARE), (700, 220))

            self.screen.blit(self.small_font.render("Move history", True, WHITE), (700, 265))
            history = self.engine.move_history
            first_move = max(0, len(history) - 10)
            if first_move % 2:
                first_move -= 1
            for index in range(first_move, len(history), 2):
                white_move = history[index]
                black_move = history[index + 1] if index + 1 < len(history) else ""
                row_text = f"{index // 2 + 1:>2}. {white_move:<8} {black_move}"
                self.screen.blit(self.small_font.render(row_text, True, WHITE), (700, 290 + (index - first_move) // 2 * 22))

        self.screen.blit(self.images[f"{self.player_color}k"], (700, 450))
        self.screen.blit(self.info_font.render("Player", True, WHITE), (785, 490))
        self._draw_control_button("Undo", self._undo_button_rect(), self.engine is not None and self.engine.can_undo)
        self._draw_control_button("Redo", self._redo_button_rect(), self.engine is not None and self.engine.can_redo)
        self._draw_control_button("Reset", self._restart_button_rect(), True)

    def _draw_promotion_choice(self) -> None:
        panel = pygame.Rect(690, 215, 260, 145)
        pygame.draw.rect(self.screen, PROMOTION_PANEL, panel, border_radius=8)
        title = self.info_font.render("Promote to", True, WHITE)
        self.screen.blit(title, title.get_rect(center=(820, 240)))
        for piece, rectangle in self._promotion_option_rects().items():
            pygame.draw.rect(self.screen, BLUE, rectangle, border_radius=6)
            # Standard promotion initials: Q, R, B, and N (knight).
            label = self.button_font.render(piece.upper(), True, WHITE)
            self.screen.blit(label, label.get_rect(center=rectangle.center))

    @staticmethod
    def _promotion_option_rects() -> dict[str, pygame.Rect]:
        return {
            piece: pygame.Rect(700 + index * 62, 275, 52, 50)
            for index, piece in enumerate(("q", "r", "b", "n"))
            if piece in PROMOTION_PIECES
        }

    def _draw_piece_square_table(self, table: list[list[int]]) -> None:
        table_square_size = 40
        offset_x = (WINDOW_SIZE[0] - BOARD_SIZE * table_square_size) // 2
        offset_y = 260
        for row in range(BOARD_SIZE):
            for column in range(BOARD_SIZE):
                intensity = min(255, max(0, table[row][column] * 30))
                color = (120, 255 - intensity, 230)
                rectangle = pygame.Rect(
                    column * table_square_size + offset_x,
                    row * table_square_size + offset_y,
                    table_square_size,
                    table_square_size,
                )
                pygame.draw.rect(self.screen, BLACK, rectangle)
                pygame.draw.rect(self.screen, color, rectangle.inflate(-2, -2))

    def _draw_version_selector(self) -> None:
        self._draw_triangle(385, 440, "left")
        label = self.button_font.render(f"DeadFish V{self.ai_version}", True, WHITE)
        self.screen.blit(label, label.get_rect(center=(500, 440)))
        self._draw_triangle(615, 440, "right")

    def _draw_color_box(self, x: int, y: int, color: str, selected: bool) -> None:
        rectangle = pygame.Rect(x, y, 100, 100)
        pygame.draw.rect(self.screen, GREEN if selected else BLACK, rectangle, border_radius=10)
        fill_color = WHITE if color == "w" else BLACK
        pygame.draw.rect(self.screen, fill_color, rectangle.inflate(-10, -10), border_radius=10)

    def _draw_triangle(self, x: int, y: int, direction: str) -> None:
        points = [(x, y), (x + 20, y - 10), (x + 20, y + 10)] if direction == "left" else [(x, y), (x - 20, y - 10), (x - 20, y + 10)]
        pygame.draw.polygon(self.screen, WHITE, points)

    def _draw_title(self, text: str, y: int) -> None:
        surface = self.title_font.render(text, True, WHITE)
        self.screen.blit(surface, surface.get_rect(center=(WINDOW_SIZE[0] // 2, y)))

    def _draw_button(self, text: str, x: int, y: int) -> None:
        rectangle = self._button_rect(x, y)
        pygame.draw.rect(self.screen, BLACK, rectangle.move(5, 5), border_radius=10)
        pygame.draw.rect(self.screen, BLUE, rectangle, border_radius=10)
        surface = self.button_font.render(text, True, WHITE)
        self.screen.blit(surface, surface.get_rect(center=rectangle.center))

    def _draw_control_button(self, text: str, rectangle: pygame.Rect, enabled: bool) -> None:
        color = BLUE if enabled else CONTROL_DISABLED
        pygame.draw.rect(self.screen, color, rectangle, border_radius=6)
        label = self.control_font.render(text, True, WHITE if enabled else PANEL_BORDER)
        self.screen.blit(label, label.get_rect(center=rectangle.center))

    def _draw_back_button(self) -> None:
        self._draw_button("Back", 20, 20)

    @staticmethod
    def _button_rect(x: int, y: int) -> pygame.Rect:
        return pygame.Rect(x, y, *BUTTON_SIZE)

    @staticmethod
    def _undo_button_rect() -> pygame.Rect:
        return pygame.Rect(700, 525, 55, 30)

    @staticmethod
    def _redo_button_rect() -> pygame.Rect:
        return pygame.Rect(763, 525, 55, 30)

    @staticmethod
    def _restart_button_rect() -> pygame.Rect:
        return pygame.Rect(826, 525, 115, 30)

    @staticmethod
    def _back_button_rect() -> pygame.Rect:
        return pygame.Rect(20, 20, *BUTTON_SIZE)

    @staticmethod
    def _load_piece_images() -> dict[str, pygame.Surface]:
        piece_codes = ("wp", "wr", "wn", "wb", "wq", "wk", "bp", "br", "bn", "bb", "bq", "bk")
        return {
            piece: pygame.transform.scale(
                pygame.image.load(ASSETS_DIRECTORY / f"{piece}.png").convert_alpha(),
                (SQUARE_SIZE, SQUARE_SIZE),
            )
            for piece in piece_codes
        }

    def _clear_selection(self) -> None:
        self.selected_square = None
        self.available_moves = []
        self.pending_promotion = None
