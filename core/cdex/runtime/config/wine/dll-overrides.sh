# Wine DLL overrides of the CDEX session. Sourced by cdex-win32-session and
# cdex-debug.
# shellcheck shell=sh disable=SC2034

# Session-wide: no Mono download (mscoree) and no Linux desktop icons from
# wineboot (winemenubuilder); only CusDeb shortcuts should remain.
# The builtin explorer.exe must stay enabled: win32u auto-spawns it as the
# desktop/driver host, and without it no Wine window can be created at all.
# It is prevented from stealing the shell role by a Wine patch instead
# (set_shell_window is only honoured for shell-enabled named desktops).
CDEX_DLL_OVERRIDES="mscoree=d;winemenubuilder.exe=d"

# The native ReactOS DLL overrides are scoped to the 32-bit shell processes:
# a global export would make 64-bit Wine processes (wineboot, services, ...)
# try to load the 32-bit native DLLs from system32 and abort.
REACTOS_DLL_OVERRIDES="desk.cpl=n;shell32=n,b;shlwapi=n,b;browseui=n,b;rshell=n,b;shdocvw=n,b;version=n,b;comctl32=b;uxtheme=b"
