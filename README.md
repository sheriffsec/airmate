# Airmate

<img align="right" width="96" height="96" src="desktop/companion.gif" alt="Airmate listens, looks around and waves">

Airmate is a desktop assistant for Linux and Windows. Ask a question about a window, preview a task, or approve a task that uses your mouse and keyboard. The animated character at the top of your primary screen changes expression as Airmate listens, works, waits for approval and finishes.

This independent project builds on [Freefall](https://github.com/walidboulanouar/freefall/tree/8fc22dd0255aebf05d1aa777dd2920ebdcdd472a), including its Python engine, Rust clients, protocol and safety checks. It adds desktop interfaces, a companion, local dictation and packaged launchers. It contains no private Skydive code and has no affiliation with OpenAI. It handles one request at a time. Voice input is push-to-dictate with a review step.

## First run

Start with **Offline demo → Try demo**. It uses a simulated screen, shows a scripted plan, and needs no login. It never acts on your desktop. Installation requires internet access to download Python dependencies unless they are cached.

| Option | What you need |
| --- | --- |
| Offline demo | No model, account or key |
| ChatGPT via Codex | Each person installs the Codex CLI, runs `codex login` and signs in with their own ChatGPT account. This route requires Codex access and uses the account's limits. No separate API key is needed. |
| Ollama | A running server on `127.0.0.1:11434` and the exact name of an installed vision model. A local model can work without Codex. Remote models may forward your data. |

Airmate checks executable ownership and permissions before starting Codex. If automatic detection fails, set `FREEFALL_CODEX_BIN` to the absolute path of a trusted executable. On Windows use the native `codex.exe`. Keep credentials out of the repository.

## Linux

Extract the Linux archive into a writable folder, or clone this repository. Open a terminal inside the folder. Use a regular user account. The packaged x86-64 helper requires glibc 2.39 or newer and the PipeWire runtime. Build from source if your distribution has a different ABI.

- Install GTK 4, PyGObject for the system Python at `/usr/bin/python3`, and either uv or Python 3.12/3.13 with venv and pip.
- The character uses GTK 3, PyGObject Cairo bindings and X11 or XWayland. The main window and capture can use native Wayland independently.
- A source checkout also needs a current stable Rust toolchain with Cargo, a C compiler, pkg-config, Clang, libclang and PipeWire development headers for Wayland.

On Debian-family distributions the following packages cover common source-build dependencies. Install Rust separately if your distribution ships an older version.

```sh
sudo apt install python3-venv python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-gtk-3.0 \
  xwayland build-essential pkg-config clang libclang-dev libpipewire-0.3-dev
./setup
./airmate --doctor
./airmate
```

Run setup once. After that, search for **Airmate** in GNOME or type `airmate` in any terminal. The command is installed under `~/.local/bin`. If your shell does not include this directory on PATH, use `~/.local/bin/airmate`. Setup preserves any unrelated command of the same name.

Keep the installation folder accessible. If you move it, update the Python environment and run `./setup --menu-only` to refresh the shortcuts. Use `./setup --no-menu` for an isolated test without shortcuts.

### Desktop support

| Desktop | Requirements and limits |
| --- | --- |
| GNOME or KDE Wayland | PipeWire and working ScreenCast, RemoteDesktop and GlobalShortcuts portals. Approve the window or monitor in the system picker. Bind the stop shortcut when asked. Control is refused if a stop shortcut cannot be bound. |
| X11 | XTest for input and X11 capture extensions. A compositor improves character transparency. |
| Other Wayland sessions | Support depends on the compositor's portals. The security model can prevent capture or control. On Wayland without XWayland, the character is unavailable. |

The **Show character** checkbox hides the animation. The character can appear in shared frames, so hide it if it covers part of your task. On GNOME use the app menu if a sandboxed terminal lacks access to your graphical session.

## Windows 10 and 11

Target systems are x64 Windows 10 version 1903 or newer and Windows 11 with an interactive desktop and capture-capable display driver. Native Windows testing is still needed.

1. Install 64-bit Python 3.13 or 3.12 with the Python launcher and Tcl/Tk.
2. Extract the complete Windows ZIP. The ZIP includes the compiled helper. When building from a Git checkout also install stable Rust for MSVC and Visual Studio Build Tools with Desktop development with C++.
3. Run **Setup.cmd** once. Then open **Airmate** from the Start menu or run `.\Airmate.cmd` in PowerShell from the installation folder. For a command-line test, run `.\Airmate.cmd --demo`.

Use a normal Windows account. Avoid elevated apps and UAC screens. Windows may block capture, input or the emergency shortcut there. The local archives are unsigned.

## Working safely

Choose a model, type a request and verify the sharing prompt. Try **Guide** with a harmless question such as “Where can I change the zoom level?” before allowing input.

| Mode | What happens |
| --- | --- |
| Dry run | A real provider receives screen information and proposes actions. No input is posted. |
| Guide | Shows instructions and can highlight an area on a snapshot. You perform the actions. |
| Background | Uses accessibility controls in a named, running application. Requires AT-SPI on Linux or UI Automation on Windows. Some apps expose few controls. |
| Drive | May click, type and switch apps. Input goes to the focused window. Stay present. |

**Stop** ends the request. On X11 and Windows press **Escape twice**. For Wayland control, use the shortcut you confirmed in the portal. Additional approval dialogs default to cancellation and expire after about a minute. Stopping cannot undo completed actions.

Real providers can receive your prompt, screenshots and accessibility information. Close private windows first. If you choose an app on Wayland, select that same window in the system picker. The local engine uses an authenticated loopback session per request. The desktop app uses an in-memory activity view. Your model service and Codex can have separate storage and retention settings.

## Dictation, memory and storage

For optional voice input run `./setup --voice` or `Setup.cmd --voice` with Python 3.12 or 3.13. Linux also needs one of `pw-record`, `parec` or `arecord`. Press **Ctrl+D** or **Dictate**, speak, then press **Finish**. Review the transcript before submitting. Recording stops after 45 seconds.

Low memory mode turns on at 3 GiB of RAM or less, or when available memory falls below 1 GiB. It limits capture to roughly 1.5 frames per second, keeps two frames and reduces resolution. You can change it in the window. For a 2 GB machine, start with typed requests and a remote model. The operating system, apps and Codex also need RAM. Performance on actual 2 GB machines remains unverified.

Run `./airmate --storage` or `Airmate.cmd --storage` for a folder breakdown. A clean packaged Linux test used about 65 MiB on disk without voice. The optional Whisper model alone adds roughly 239 MiB plus speech libraries. In one local transcription test the speech process peaked near 954 MiB of RAM. Python, Cargo and model-manager caches outside the folder are additional. Setup removes temporary Rust build files after a successful build. Source builds still need temporary disk space.

## Development and verification

```sh
.venv/bin/python -m unittest discover -s tests
cargo test --locked --manifest-path clients/Cargo.toml --workspace --features freefall-linux/pipewire,desktop-session/pipewire
FREEFALL_LOW_MEMORY=0 .venv/bin/python tests/desktop_e2e.py
FREEFALL_LOW_MEMORY=1 .venv/bin/python tests/desktop_e2e.py
PYTHONPATH=desktop xvfb-run -a /usr/bin/python3 tests/gtk_smoke.py
PYTHONPATH=desktop xvfb-run -a .venv/bin/python tests/windows_smoke.py
```

The Linux integration tests use Xvfb and GTK fixtures. They inject a scripted model response and verify the text in a real test field. The GNOME demo and character were also checked in a virtual Wayland session. The Windows executable completed an offline demo under Wine. These checks leave native Windows capture, live GNOME portal control and hosted model quality unverified.

Run `python tools/package.py linux` or `python tools/package.py windows` from the Git checkout after building the corresponding x64 helper into `dist`. The packaging script includes tracked runtime files and the helper. It excludes environments, local models, logs and personal settings. Regenerate the original animation frames with `/usr/bin/python3 tools/draw_companion.py` using PyGObject, Rsvg and Cairo.

The engine retains the upstream `freefall` module, Rust crate names and `FREEFALL_*` configuration keys. See the [MIT license](LICENSE) for attribution.
