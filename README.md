<p align="center"><img src="ui/foulbrood-hive.png" alt="FoulBrood bee" width="160"></p>

# FoulBrood II

**Swarm Global. Hive Local.**

A Hive board for playing, exploring positions and reviewing games, with the FoulBrood engine built in. Play it yourself, against the engine, or put it online on hivegame.com with a bot account. Any UHP engine can be connected too.

## Downloads

FoulBrood II v1.0 for Mac (Apple Silicon) and Windows (Intel/AMD 64-bit): see [Releases](https://github.com/georgeyanceyjr-hash/Foulbrood/releases). Everything is included: nothing else to install.

## Features

- Human play and UHP engine play, including engine-versus-engine games and game clocks.
- Position setup and analysis; full-game review with played/preferred comparisons and move differences.
- Engine information in player bars, gold White suggestions and blue Black suggestions.
- Board flip, rotation, zoom, auto fitting and optional notation that follows board orientation.
- Traditional and Analytic notation, move history, PGN/JSON import/export and hivegame.com imports.
- Save and load reviewed games as PGN, preserving analysis; resume interrupted reviews.
- Light and dark themes, sound and spoken countdown controls.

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
