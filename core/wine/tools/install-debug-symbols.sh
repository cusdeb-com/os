#!/bin/sh
# Extract debug symbols from an unstripped i386 Wine install tree into
# /usr/lib/debug/.build-id. PE files get a second path in GUID byte order,
# which is where Wine's dbghelp looks for them.
# Usage: install-debug-symbols.sh UNSTRIPPED_ROOT DESTDIR

set -eu

src=$1/usr/lib/wine
dbg=$2/usr/lib/debug/.build-id

for d in i386-windows i386-unix; do
	[ -d "$src/$d" ] || { echo "not found: $src/$d" >&2; exit 1; }
done

debug_path() {
	echo "$dbg/$(printf %.2s "$1")/${1#??}.debug"
}

for f in "$src"/i386-windows/*; do
	id=$(i686-w64-mingw32-objdump -p "$f" 2>/dev/null |
		sed -n 's/.*RSDS signature \([0-9a-f]*\).*/\1/p')
	if [ -z "$id" ]; then
		echo "no build-id: $f" >&2
		continue
	fi
	out=$(debug_path "$id")
	mkdir -p "${out%/*}"
	# The debug flag makes --only-keep-debug keep the .eh_frame contents:
	# dbghelp crashes on a NOBITS .eh_frame, gdb warns if it is missing.
	i686-w64-mingw32-objcopy --only-keep-debug \
		--set-section-flags .eh_frame=contents,alloc,load,readonly,data,debug \
		"$f" "$out"
	chmod 644 "$out"
	# Same byte swap as guid_link in core/cdex/Makefile.
	guid=$(echo "$id" |
		sed 's/^\(..\)\(..\)\(..\)\(..\)\(..\)\(..\)\(..\)\(..\)/\4\3\2\1\6\5\8\7/')
	link=$(debug_path "$guid")
	mkdir -p "${link%/*}"
	ln -sf "../${out#"$dbg"/}" "$link"
done

for f in "$src"/i386-unix/*; do
	id=$(readelf -n "$f" 2>/dev/null | sed -n 's/.*Build ID: \([0-9a-f]*\).*/\1/p')
	if [ -z "$id" ]; then
		echo "no build-id: $f" >&2
		continue
	fi
	out=$(debug_path "$id")
	mkdir -p "${out%/*}"
	objcopy --only-keep-debug "$f" "$out"
	chmod 644 "$out"
done
