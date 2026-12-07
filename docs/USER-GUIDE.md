# FoulBrood II user guide

*Swarm Global. Hive Local.*

## Install

**Mac (Apple Silicon):** extract the ZIP and drag FoulBrood II into Applications. The first time only, right-click it and choose Open, then Open again. macOS warns that it cannot check the developer, because the app is not signed through Apple. If there is no Open button, go to System Settings > Privacy & Security > Open Anyway.

**Windows (64-bit):** right-click the ZIP, choose Extract All, and double-click FoulBrood II.exe. Keep the Resources folder beside it. If Windows shows "Windows protected your PC", choose More info, then Run anyway.

Everything is included: Python, the FoulBrood engines and the hivegame.com bot. Nothing else needs installing. The board opens in your browser.

Your settings, games and logs are kept in Documents/FoulBroodData (Mac) or %LOCALAPPDATA%\FoulBrood II (Windows).

## The pages

- **Local:** play a game on this computer, against a person or an engine. Engine insight shows the engine's suggestions and score.
- **Online:** log in with a hivegame.com **bot account** and let an engine play there: accept challenges, open your own, or challenge a player. Only bot accounts can log in this way; ask hivegame.com to make an account a bot. While the bot is playing a game, the computer is kept awake.
- **Analysis:** study a position, review a whole game (each move graded against the engine's choice), or arrange pieces freely.
- **Archive:** every finished game is saved here. Filter by player, opponent, colour, result, opening or dates (Played from / Played to, both days included), open a game in Analysis, or get a report on patterns across the games shown. Star games to keep them; **Delete shown games** removes every game in the list as shown (all of them, if nothing is filtered) except starred games.
- **Engine:** the engines this board can use. The two FoulBrood engines are built in. Add any other UHP engine (for example Mzinga or Nokamute, downloaded separately) with Browse and Add & connect. Resources shows what this computer has, what each engine is programmed to use, and what it is using now.

## Scores

Position scores run from −100 (Black wins by force) to +100 (White wins by force), from White's side.

## Problems

In About (click the bee), **Copy details** copies the version, system and the end of the log, ready to paste into a bug report on GitHub. Restart there starts FoulBrood again.
