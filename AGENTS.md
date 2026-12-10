# Installing LocalSubs (for coding agents)

LocalSubs makes subtitles for videos on the user's Mac, offline. These are the
steps to install it, check it, and open it for someone who does not use the
Terminal. Talk to the user in their language and in plain words.

## Before you start

- Only macOS on Apple silicon is supported. Check with
  `sysctl -n hw.optional.arm64`: it must print `1`. If it does not, stop and
  tell the user LocalSubs does not run on this computer yet.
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
