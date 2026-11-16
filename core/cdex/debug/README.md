# cdex-debug

Debugging CDEX (ReactOS user mode), Wine and Windows programs in a CDEX
session with gdb. Maintainer notes: [NOTES.md](NOTES.md).

## Install

On the CDEX machine:

```sh
sudo apt install cdex-debug cdex-dbg
```

Wine symbols (`wine-dbg`, 32-bit Wine only) are not in the apt repository.
Build them in the working copy and install `wine` and `wine-dbg` from that
one build, because the symbols are found by build-id:

```sh
make -C core/wine build DBG=1
cd core/wine/.wine-build/packages
sudo apt install ./wine_VERSION_amd64.deb ./wine-dbg_VERSION_amd64.deb
```

Run `cdex-debug` as the session user on the CDEX machine, locally or over
SSH: gdb reads the PE files from the prefix and the symbols from
`/usr/lib/debug`. Programs open on `$DISPLAY`, or on `:0` when it is unset.

Sources come from `$CDEX_SRC` and `$WINE_SRC`, else from
`~/.config/cdex-debug.conf`, else `core/cdex/src` and `core/wine/src` found
upwards from the current directory. The Start menu entry and IDEs opened
outside the working copy need the config file:

```
CDEX_SRC=/home/me/os/core/cdex/src
WINE_SRC=/home/me/os/core/wine/src
```

A source tree whose path contains whitespace, quotes or backslashes is not
used: gdb cannot take such a path in its source path settings.

Apply the quilt patches (`make -C core/cdex patch`, `make -C core/wine
patch`), otherwise line numbers do not match; `cdex-debug` warns about it.

## Targets

`<target>` is a wpid, the name of a running Windows process
(`reactos-explorer`, `.exe` optional), or a program to launch:
`C:\path\app.exe`, a unix path, or a name in `C:\reactos` (`winmine`).
Running processes are attached to, everything else is launched. Programs
from `C:\reactos` get the ReactOS DLL overrides of the session. A name
shared by several processes is an error: use the wpid from `cdex-debug ps`.

A wpid (Windows process id) is written as `cdex-debug ps` prints it: `0x`
and hex digits (`0x000001d0` or `0x1d0`). A number without `0x` is never a
wpid; `cdex-debug unix` takes it as a unix pid, the other commands reject
it.

## gdb basics

`cdex-debug gdb` prints a short command list at start; `cdex-help` prints it
again. Things specific to CDEX:

- stdcall functions have decorated names: `break 'wWinMain@16'`;
- `WCHAR` strings print as text (`L"WineMine"`), `p/x exStyle` prints hex;
- a launched program starts stopped inside `ntdll`: set breakpoints, then `c`;
- `detach` or `quit` leaves gdb, the program keeps running.

## Terminal

```sh
cdex-debug ps                      # Windows processes (wpid, threads, name)
cdex-debug gdb winmine             # launch under gdb
cdex-debug gdb reactos-explorer    # attach to a running process
```

```
(gdb) break CreateWindowExW
(gdb) c
Breakpoint 1, CreateWindowExW@48 (exStyle=0, className=0x72fdec L"WineMine", ...)
    at ../../src/dlls/user32/win.c:451
(gdb) bt
#0  CreateWindowExW@48 (...) at ../../src/dlls/user32/win.c:451
#1  0x00403a43 in wWinMain@16 (...) at /base/applications/games/winmine/main.c:1131
(gdb) frame 1
(gdb) list
(gdb) detach
```

From the desktop: `Programs > Administrative Tools > Debugger` (appears
after the next login) lists the running processes (Attach) or opens an
`.exe` (Launch program...) and runs `cdex-debug gdb` on it in an xterm.

## IDE

```sh
cdex-debug serve winmine           # or a wpid / running process name
cdex-debug serve --port 2400 reactos-explorer
```

`serve` starts only the proxy on `localhost:2345` (or `--port`) and prints
how to connect:

```
cdex-debug: serving C:\reactos\winmine.exe until the debugger detaches (Ctrl-C to cancel)
cdex-debug: gdb -x /home/me/.cache/cdex-debug/gdbinit -ex 'target remote localhost:2345'
cdex-debug: VS Code: /usr/share/cdex-debug/vscode/
```

Any gdb frontend on the CDEX machine connects this way. From another
machine, run gdb on the CDEX machine over SSH (VS Code: Remote-SSH). Ctrl-C
before a debugger connects ends a program `serve` launched and leaves an
attached one running; after that it only stops `serve`, and the program
stays with the debugger.

One `serve` runs per port. If the port is taken, `serve` says so and exits;
a process it attached to keeps running.

## VS Code

Needs the C/C++ extension (`ms-vscode.cpptools`). Copy the example into the
workspace (or merge it into existing files):

```sh
mkdir -p .vscode
cp /usr/share/cdex-debug/vscode/*.json .vscode/
```

Run "CDEX (cdex-debug serve)" (F5): it asks for the target (default
`winmine`; a running one is attached to), starts `cdex-debug serve` as a
background task and connects gdb to it. The program runs until a
breakpoint; set them in the editor or as function breakpoints
(`CreateWindowExW`). Pause stops the program, Stop detaches. To use another
port, change 2345 in both files. Over Remote-SSH it is the same: open the
working copy on the CDEX machine and install the C/C++ extension there.

## Other commands

```sh
cdex-debug winedbg winmine            # interactive winedbg with the source dir set
cdex-debug bt reactos-explorer        # all-thread backtrace, then detach
cdex-debug trace relay|snoop|seh|win <exe> [args]   # WINEDEBUG trace to ~/.cache/cdex-debug/
cdex-debug crash enable               # collect crashes, no crash dialog
cdex-debug crash list | show [id] | replay <id|file.mdmp>
cdex-debug crash disable              # back to Wine defaults
cdex-debug unix <pid|wpid|name>       # gdb -p on the unix side (ntdll.so, winex11)
```

`trace` presets: `relay` (`+relay`, noisy DLLs temporarily excluded),
`snoop` (`+snoop`, calls between native ReactOS DLLs), `seh`
(`+seh,+loaddll,+module`), `win` (`+win,+msg`). The registry exclude lists
are restored afterwards, also on Ctrl-C; override them with
`CDEX_TRACE_EXCLUDE`. Only one `relay` and one `snoop` trace run at a time.

Crash reports (`.txt`: exception, registers, backtrace; `.mdmp`: minidump)
go to `%LOCALAPPDATA%\CDEX\crashes`. `replay` opens dumps of 32-bit programs
in a 32-bit prefix, `~/.local/share/cdex-debug/wine32` (about 170 MB),
created on first use. The handler is a registry setting of the prefix, and
`cdex-debug crash disable` removes it. If the package is removed while the
handler is enabled, the setting stays and runs Wine's own handler.

`unix` takes a unix pid, a wpid or a process name. It runs `gdb` via `sudo`
when `kernel.yama.ptrace_scope` is 1 or more; run `cdex-debug` itself
without `sudo`. That gdb is root. It takes commands only from its command
line and `/usr/share/cdex-debug/unix-libs.py`, and it reads the files the
process has mapped (the `.so` paths in `/proc/PID/maps`), their debug files
and the sources. A program you do not trust can make it parse files of its
choice; on a development machine `sudo sysctl kernel.yama.ptrace_scope=0`
lets gdb attach as you instead.

## Limits

- The proxy port is bound to 127.0.0.1, but any local process of any user
  can connect to it while it waits for gdb. A connection reads and writes
  the memory and registers of the program, which is code execution as you.
  `gdb` and `bt` wait on a random port for about a second. `serve` waits on
  a known port until the debugger connects: do not leave it waiting on a
  machine that other people use.
- A process is stopped from the moment it is attached until a debugger
  connects and continues it. `serve reactos-explorer` freezes the desktop
  until then.
- One debugger per process. `kill` detaches like `quit`. If the gdb
  connection drops, the proxy restores the bytes gdb replaced with int3,
  clears hardware breakpoints and watchpoints (if it could stop the
  program), and detaches. If the proxy (`winedbg`) is killed, the program
  dies with it.
- Programs with several threads. When several threads reach a breakpoint
  at the same time, gdb can abort with `internal-error: finish_step_over`;
  the proxy then detaches and the program keeps running. Hardware
  breakpoints and watchpoints (`hbreak`, `watch`, data breakpoints in VS
  Code) can hang the proxy after a few hits: gdb prints `Ignoring packet
  error` and cannot detach, the program stays stopped, and only killing
  `winedbg` ends it, together with the program. Both are upstream winedbg
  behaviour. Use hardware breakpoints and watchpoints only in
  single-threaded programs.
- A program whose path has characters outside the ANSI code page of the
  prefix (Cyrillic, for example) cannot be launched: winedbg takes its
  arguments in that code page. Attach to it instead.
- A launched program keeps writing to the terminal of `cdex-debug` after
  gdb has detached, so a pipe that reads the output of `cdex-debug` stays
  open until the program exits.
- Symbols: CDEX (`cdex-dbg`) and 32-bit Wine (`wine-dbg`). 64-bit Wine and
  programs without DWARF show exported names only.
