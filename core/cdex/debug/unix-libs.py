# Sourced by "cdex-debug unix": load the unix .so files of the Wine process
# from /proc/PID/maps; they are not in gdb's link map.
seen = set()
loaded = 0
pid = gdb.selected_inferior().pid
for line in open("/proc/%d/maps" % pid) if pid else ():
    f = line.rstrip("\n").split(None, 5)
    if len(f) < 6 or f[2] != "00000000" or ".so" not in f[5] or f[5].endswith(" (deleted)") or f[5] in seen:
        continue
    seen.add(f[5])
    path = f[5].replace("\\", "\\\\").replace('"', '\\"')
    try:
        gdb.execute('add-symbol-file "%s" -o 0x%s' % (path, f[0].split("-")[0]), to_string=True)
        loaded += 1
    except gdb.error:
        pass
print("cdex-debug: loaded %d unix libraries" % loaded)
