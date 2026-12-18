# Contributing to Omarchy Gemini Voice

Thanks for wanting to help! Bug reports, feature ideas, translations and pull
requests are all welcome. Small, focused PRs are the easiest to review.

## Ways to help

- **Report a bug** — open an [issue](https://github.com/juan-LARRAYA/omarchy-gemini-voice/issues/new/choose) with the bug template (it asks for the logs we need).
- **Suggest a feature or a new voice tool** — use the feature template and describe what you would *say* and what should happen.
- **Translate** — add `i18n/<lang>.json` copying every key from `i18n/en.json`.
- **Send code** — fork, branch, and open a PR against `main`.

Not sure where to start? Look for issues labelled
[`good first issue`](https://github.com/juan-LARRAYA/omarchy-gemini-voice/labels/good%20first%20issue)
or [`help wanted`](https://github.com/juan-LARRAYA/omarchy-gemini-voice/labels/help%20wanted).

## Development setup

You need Omarchy (Hyprland + Quickshell), `node` 22+ and PipeWire. Work from
your own fork and install that checkout as the plugin:

```bash
git clone https://github.com/<you>/omarchy-gemini-voice.git
cd omarchy-gemini-voice
# use your checkout as the installed plugin (remove any previous install first)
omarchy plugin remove juanlarraya.gemini-voice --yes 2>/dev/null
ln -s "$PWD" ~/.config/omarchy/plugins/juanlarraya.gemini-voice
omarchy plugin enable juanlarraya.gemini-voice
node bin/omarchy-gemini-voice.mjs set-key    # stores *your own* Gemini API key (chmod 600)
node bin/omarchy-gemini-voice.mjs doctor     # dependency and key check
```

Run the engine in the foreground to see what it does:

```bash
node bin/omarchy-gemini-voice.mjs start    # then: status | mute | stop
```

Runtime state and the log live in `$XDG_RUNTIME_DIR/omarchy-gemini-voice/`.

## Project layout

| Path | What it is |
| --- | --- |
| `manifest.json` | Omarchy plugin manifest (`juanlarraya.gemini-voice`, bar widget). |
| `BarWidget.qml` | Bar icon and popup card (Quickshell / QML). |
| `bin/omarchy-gemini-voice.mjs` | The engine: Gemini Live WebSocket, PipeWire audio, tools, and the `set-key`, `config` and `doctor` commands. |
| `bin/omarchy-gemini-music.py` | Music helper (`yt-dlp` + `mpv` IPC, MPRIS fallback). |
| `i18n/*.json` | UI strings (`en`, `es`). |
| `tests/test.mjs` | Test suite (no network, no API key needed). |

### Adding a voice tool

1. Declare it in `getToolDeclarations()` in `bin/omarchy-gemini-voice.mjs`.
2. Implement it as a `case` in `executeTool()`.
3. Validate every argument the model sends (see `validateHttpUrl`,
   `validateHyprAddress`, `validateHerdrId`) and return output through
   `wrapUntrusted()`.
4. If it can run commands, type keys or reach the network beyond Gemini, put it
   behind a config flag that is **off by default** (like `allowShell`).
5. Add a test to `tests/test.mjs`.

## Before opening a PR

```bash
node tests/test.mjs                       # must print ALL OMARCHY-GEMINI-VOICE TESTS PASSED
omarchy plugin validate "$PWD"            # if you are on Omarchy
```

The same tests run in GitHub Actions on every PR. Outside Hyprland the live
Hyprland check is skipped automatically.

Please also:

- keep the safe defaults (`allowShell`, `allowWorker`, `allowKeyboard`,
  `allowLocalUrls`, `logTranscripts` stay `false`);
- never commit API keys, `config.json`, logs or personal paths;
- add new UI strings to **both** `i18n/en.json` and `i18n/es.json`;
- describe how you tested it (which mic/speakers, which Omarchy version).

## Security issues

Please do not open public issues for vulnerabilities; see [SECURITY.md](SECURITY.md).

By contributing you agree that your work is released under the [MIT License](LICENSE).
