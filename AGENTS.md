# Installing LocalSubs (for coding agents)

LocalSubs makes subtitles for videos on the user's Mac or Windows PC, offline. These are the
steps to install it, check it, and open it for someone who does not use the
Terminal. Talk to the user in their language and in plain words.

## Before you start

- Supported: macOS on Apple silicon, and 64-bit Windows 10 or 11 on an Intel
  or AMD processor. On a Mac, `sysctl -n hw.optional.arm64` must print `1`.
  On Windows, `$env:PROCESSOR_ARCHITECTURE` must print `AMD64`. Otherwise
  stop and tell the user LocalSubs does not run on this computer yet.
- The steps below are for macOS. On Windows, see "Windows" at the end.
- Do not use `sudo` and do not install Homebrew or system packages. The
  installer needs neither.
- Tell the user what will be installed and get their OK before running it:
  - `uv` (Python manager) in `~/.local/bin`, if it is missing.
  - LocalSubs and its libraries in `~/.localsubs` (about 220 MB), plus
    Python 3.11 kept by uv in `~/.local/share/uv` (about 75 MB).
  - FFmpeg with subtitle support in `~/.localsubs/bin` (a 60 MB download,
    about 130 MB on disk), only if the Mac does not already have one with
    libass.
  - The `localsubs` command in `~/.local/bin`, plus one PATH line in
    `~/.zshrc` if that folder is not on PATH yet.
  - Exported videos and subtitles go to `~/Desktop/LocalSubs`.

## Install

```bash
curl -fsSL https://raw.githubusercontent.com/loui89/LocalSubs/main/install.sh | bash
```

It takes a few minutes the first time. It ends with `LocalSubs quedó
instalado.` Any failure prints a line starting with `No se pudo instalar
LocalSubs:` and the reason. Network errors are usually fixed by running the
same line again. Running it again later also updates LocalSubs.

## Check

Use the full path, because your shell may not have the new PATH yet:

```bash
~/.local/bin/localsubs --help
```

It must print the usage text in Spanish.

## Open

Run it in the background so it keeps serving:

```bash
~/.local/bin/localsubs
```

It opens the browser at `http://127.0.0.1:8760`. If that port is taken, add
`--puerto 8761`. Leave it running while the user works. To close it, stop that
process, or tell the user to press Control + C in its Terminal window.

Tell the user:

- Drag a video into the window, pick a language and a quality, and press
  Transcribir.
- The first transcription downloads a Whisper model once: 145 MB (Rápida),
  490 MB (Equilibrada) or 1.6 GB (Máxima). The app shows the size first.
- Next time, they can open a Terminal and type `localsubs`.

## Uninstall

```bash
rm -rf ~/.localsubs ~/.local/bin/localsubs
```

Then delete the line ending in `# localsubs: PATH` from `~/.zshrc` if it is
there. This keeps the user's videos in `~/Desktop/LocalSubs` and `uv`. Ask
before removing either.

## Windows

Same rules: no administrator rights, nothing installed system-wide. Tell the
user what goes where and get their OK first:

- `uv` in `%USERPROFILE%\.local\bin`, if it is missing.
- LocalSubs and its libraries in `%USERPROFILE%\.localsubs`.
- FFmpeg with subtitle support in `%USERPROFILE%\.localsubs\bin` (a 120 MB
  download), checked against its published SHA-256.
- The `localsubs.cmd` command in `%USERPROFILE%\.local\bin`, added to the
  user's PATH.
- Exported videos go to the user's Desktop, in `LocalSubs` (following OneDrive
  if it moved the Desktop).

Install from PowerShell:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/loui89/LocalSubs/main/install.ps1 | iex"
```

Check with `& "$HOME\.local\bin\localsubs.cmd" --help`, and open it with
`& "$HOME\.local\bin\localsubs.cmd"` running in the background. Uninstall:

```powershell
Remove-Item -Recurse -Force "$HOME\.localsubs", "$HOME\.local\bin\localsubs.cmd"
```
