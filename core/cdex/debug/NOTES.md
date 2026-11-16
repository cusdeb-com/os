# cdex-debug: maintainer notes

## Pieces

- `cdex-debug` starts `winedbg --gdb`, the gdb proxy, and connects gdb to
  it. The proxy drives the program through the Win32 debug API and gives
  gdb the module list with unix paths. gdb opens those PE files itself and
  finds their symbols by build-id under `/usr/lib/debug/.build-id`, so it
  runs on the CDEX machine as the session user.
- A 32-bit Windows program is a 32-bit Linux process (Wine is built as
  `build64` plus `build32 --with-wine64`), so gdb sees plain i386.
- Start menu: `create-cusdeb-shortcuts.js` creates the Debugger shortcut at
  login while `Z:\usr\bin\cdex-debug` exists. It writes `debugger` to
  `C:\cusdeb\launch-request`; `cdex-taskbar-bridge` runs `cdex-debug menu`.
- Launched programs get the DLL overrides of the session from
  `/usr/share/cusdeb/cdex/dll-overrides.sh` (`cdex-base`), which
  `cdex-win32-session` sources as well.

## Symbol packages

- `cdex-dbg`: `core/cdex/Makefile` builds with `SEPARATE_DBG`, which keeps
  the DWARF in `symbols/<module>`; otherwise `rsym` turns it into `.rossym`,
  which gdb and winedbg cannot read. `-Wl,--build-id` gives each PE a
  build-id. The install step fails if an artifact lacks either.
- Each debug file is installed under `.build-id` at the id in `objdump`
  byte order, where gdb looks, with a symlink at the id in GUID byte order,
  where Wine's dbghelp looks.
- The debug file gets the `.eh_frame` contents of the image: dbghelp
  crashes on the empty (NOBITS) section and gdb warns when it is missing.
- `cdex-dbg` is an ordinary package, because CI does not publish
  `*-dbgsym_*`.
- `wine-dbg` (i386 only) exists only with the `pkg.wine.dbg` build profile
  (`DBG=1`). `tools/install-debug-symbols.sh` takes the symbols from a
  second, unstripped `install-lib` of `build32`. `dh_dwz` skips the package:
  dbghelp cannot read dwz-compressed DWARF.
- `wine-dbg` is not published: the `.deb` is about 129 MB and the apt
  repository is a GitHub branch with a 100 MB file limit.

## Wine patches

- `0027-winedbg-gdbproxy-loopback-detach.patch`: the gdb proxy listens on
  127.0.0.1 only and detaches in the cases where upstream kills the program
  or leaves it stopped. The patch header lists them.
- `0028-dbghelp-elf-module-real-path.patch`: dbghelp reports the path of
  ELF modules, so the proxy names the unix libraries and gdb loads them.
- `0029-kernelbase-debugger-environment.patch`: the crash handler gets an
  intact environment when `WINEDEBUG` is set; without it `%LOCALAPPDATA%`
  in `crash.cmd` is damaged.
- `0030-winedbg-source-path-env.patch`: winedbg takes its source search
  path from `WINEDBG_SOURCE_PATH`, so `cdex-debug winedbg` and `crash
  replay` list the source at the first stop.

## Crash handler

- The AeDebug command line goes through `swprintf` with the pid and the
  event handle, so it takes each once and must contain no other `%`. The
  command puts them in a variable (`cmd /v:on`, `!a!`) and runs `crash.cmd`
  if the file exists, else `winedbg --auto`, which is what Wine runs when
  the value is not set.
- `crash disable` deletes the `Debugger` and `Auto` values; Wine then uses
  its built-in defaults, the same as the ones in `wine.inf`.

## Known limits of Wine 11.19

- winedbg shows only the first export of a DLL without DWARF, and the
  32-bit `ntdll` and `kernel32` as `--none--`. gdb is not affected.
- dbghelp reads no DWARF 5 names: CDEX uses `-gdwarf-2`, Wine `-gdwarf-4`.
- The proxy knows the breakpoint and single-step codes of the old WoW64
  mode only, which is the mode this build uses.
