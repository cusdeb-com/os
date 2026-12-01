# XEmbed proxy for CDEX

This package builds KDE's `xembedsniproxy` for use with the CDEX SNI watcher.
The Debian package installs the proxy at `/usr/lib/cdex/xembedsniproxy`.

The files in `src/` are from the [Plasma Workspace 6.3.6 release archive][archive]
used by Debian source package `4:6.3.6-2`. The import contains the proxy's C++
sources, D-Bus interface definitions and the shared `c_ptr.h` header. Debian's
patches for that release do not change these files.

[archive]: https://deb.debian.org/debian/pool/main/p/plasma-workspace/plasma-workspace_6.3.6.orig.tar.xz

Archive SHA-256: `5a572c78587018bc7b64cf7fd691a8f058fde030ffcb988e1e4d7c01a3e878c0`.

Run `rtk make build` in this directory. It builds the package in a Debian trixie
container and writes the result to `.xembed-build/packages/`.
