#!/usr/bin/env bash
set -euo pipefail
OUT=build/diagnostik-emulator
mkdir -p "$OUT"
exec > >(tee "$OUT/kvm.txt") 2>&1

user="$(id -un)"
test "$(id -u)" -ne 0
test -c /dev/kvm || { echo "::error::Tidak ada /dev/kvm"; exit 1; }
getent group kvm
ls -ln /dev/kvm

sudo usermod -aG kvm "$user"
getent group kvm

helper="$RUNNER_TEMP/pilun-dengan-kvm"
cat > "$helper" <<'SH'
#!/usr/bin/env bash
set -euo pipefail
user="$(id -un)"
test "$(id -u)" -ne 0
exec sudo -n -H -u "$user" -g "$(id -gn)" \
  --preserve-env=ANDROID_HOME,ANDROID_SDK_ROOT,ANDROID_AVD_HOME \
  -- "$@"
SH
chmod 700 "$helper"

"$helper" id
"$helper" "$(command -v python)" - "$(id -u)" <<'PY'
import fcntl
import grp
import os
import sys

uid = os.geteuid()
if uid == 0 or uid != int(sys.argv[1]):
  raise SystemExit(f"UID proses uji tidak sesuai: {uid}")
gid = grp.getgrnam("kvm").gr_gid
if gid not in {*os.getgroups(), os.getegid()}:
  raise SystemExit(f"GID kvm {gid} belum aktif pada proses uji")
fd = os.open("/dev/kvm", os.O_RDWR)
try:
  api = fcntl.ioctl(fd, 0xAE00, 0)
  if api != 12:
    raise SystemExit(f"Versi API KVM tidak sesuai: {api}")
  vm = fcntl.ioctl(fd, 0xAE01, 0)
  os.close(vm)
  print(f"UID {uid}, GID kvm {gid} aktif, KVM API {api}: VM uji berhasil dibuat.")
finally:
  os.close(fd)
PY
