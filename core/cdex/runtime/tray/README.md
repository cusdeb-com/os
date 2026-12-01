# Linux tray icons

CDEX displays StatusNotifierItem icons through its SNI bridge. The required
`cdex-xembed` package provides `xembedsniproxy` for legacy X11 tray icons and is
installed as a dependency of `cdex-base`.

Each graphical CDEX session starts one proxy after the SNI bridge has claimed
the session's watcher names. The proxy remains idle until X11 applications
request the legacy system tray. The bridge stops it when the session ends. If
the executable cannot be started, regular SNI support remains available and
the bridge records the error in `~/cdex-sni-bridge.log`.
