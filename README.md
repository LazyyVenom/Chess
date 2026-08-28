# DeadFish

A small PyGame chess application with the DeadFish computer opponent.

## Run

```powershell
python -m pip install -r requirements.txt
python main.py
```

## Structure

- `engine/` owns board state, legal moves, check detection, and move application.
- `ai/` contains DeadFish and uses the engine for every simulated and applied move.
- `ui/` contains PyGame rendering, menus, and one-pass-per-frame event routing.
- `utils/` stores the piece-square evaluation tables.
- `assets/` contains chess-piece images.
