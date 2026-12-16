<p align="center"><img src="ui/foulbrood-hive.png" alt="FoulBrood bee" width="160"></p>

# FoulBrood

**Swarm Global. Hive Local.**

A Hive board for playing, exploring positions and reviewing games, with the FoulBrood engine built in. Play it yourself, against the engine, or put it online on hivegame.com with a bot account. Any UHP engine can be connected too.

## Downloads

FoulBrood v1.0 for Mac (Apple Silicon) and Windows (64-bit, Windows on ARM included): [download the latest release](https://github.com/georgeyanceyjr-hash/Foulbrood/releases/latest). Everything is included: nothing else to install.

## Features

- **The FoulBrood engine built in**, with its opening book: play against it, watch it play, or ask it for help on any page.
- **Local:** play at one board against a friend or an engine, or watch two engines play, with game clocks, takebacks, draw offers and game-over splash screens.
- **Online on hivegame.com:** log in with a bot account and let FoulBrood (or any UHP engine) play there. Open challenges at every standard time control, accept challenges automatically (from bots, humans or both; rated, casual or both; in a time range you choose), or play the moves yourself.
- **Watch live hivegame.com games** on the board, full screen, with the engine's thoughts on either player.
- **Engine insight for each side**, shown in the player bars and as gold (White) and blue (Black) moves on the board.
- **Analysis:** set up any position, explore it with the engine, or have it review a whole game move by move.
- **Archive:** every game you or the bot play is saved automatically, with players, ratings and results; watched games when you choose. Star, search, reopen in Analysis, or export to PGN.
- **Any UHP engine** (Mzinga, Nokamute and others) can be added alongside the built-in one.
- Light and dark themes, a full-screen board, sound effects, and Check for updates in the About box.

## Start here

[User guide](docs/USER-GUIDE.md) · [Build from source](docs/BUILD.md) · [Changes](docs/CHANGELOG.md) · [Validation and limits](docs/VALIDATION.md)

Other UHP engines, such as [Mzinga](https://github.com/jonthysell/Mzinga/releases) or [Nokamute](https://github.com/edre/nokamute/releases), can be added in the Engine panel. Keep each engine with its companion files.

The Rust rules helper is included to validate moves and maintain board state. It is separate from the playing engine you select. Search modules remain in the source because the shared Rust library references them; this repository is the viewer source snapshot.

## Source layout

`ui/` contains the interface, Python service, engine adapters, launchers and packagers. `src/` contains the supporting Rust library and helper binaries. `tests/`, `ui/test_*` and their fixtures cover rules and viewer behavior.

## Feedback

Report bugs or suggest improvements on the [Issues page](https://github.com/georgeyanceyjr-hash/Foulbrood/issues). For a bug report, include whether you use Mac or Windows, what you were doing, and what went wrong. A screenshot can help.

## License

FoulBrood's original code is available under the [MIT license](LICENSE). Notices for third-party components are included with each download.
