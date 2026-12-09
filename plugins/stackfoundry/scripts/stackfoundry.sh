#!/bin/sh
# stackfoundry helper CLI launcher. Finds Python >= 3.11 and runs the CLI isolated (-I: no user site, no env
# overrides, no script directory on sys.path), so a planted module in the user's repo is never imported.
# Usage: sh <plugin root>/scripts/stackfoundry.sh <subcommand> [args]   (--help lists them)
# Windows without sh: pwsh -NoProfile -File <plugin root>/scripts/stackfoundry.ps1 <subcommand> [args]

here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1
cli="$here/stackfoundry/cli.py"

ok() {
  "$@" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1
}

# The absolute path of a program on PATH, or nothing. A relative PATH entry (`.`, or an empty one) would find a
# copy planted in the repo the hook runs in; git is resolved the same way (scripts/stackfoundry/gitutil.py git_exe).
# PATH is walked by hand: `command -v` in bash turns a relative entry into an absolute path under the current folder.
abspath() {
  old_ifs=$IFS
  IFS=:
  set -f
  for dir in $PATH; do
    case "$dir" in
      /*|[A-Za-z]:[\\/]*)
        if [ -f "$dir/$1" ] && [ -x "$dir/$1" ]; then
          IFS=$old_ifs; set +f
          printf '%s\n' "$dir/$1"
          return 0
        fi ;;
    esac
  done
  IFS=$old_ifs; set +f
  return 1
}

# Git Bash and other MSYS shells hand python.exe a Windows form of "$cli" (/c/... -> C:/...) only while MSYS path
# conversion is on. Users who switch it off for Docker (MSYS_NO_PATHCONV, MSYS2_ARG_CONV_EXCL) would get exit 2 from
# Python, which a hook reads as "block". Convert it here in that case only (cygpath exists only under MSYS and
# Cygwin), so the usual call starts no extra process. MSYS_NO_PATHCONV turns conversion off even when set to an empty
# value, so test whether a variable is set, not whether it holds something. Cygwin never converts arguments for a
# Windows program, so a /cygdrive/ path is converted too (a Cygwin install with another cygdrive prefix is not seen).
wincli=
noconv=
if [ -n "${MSYS_NO_PATHCONV+x}" ] || [ -n "${MSYS2_ARG_CONV_EXCL+x}" ]; then
  noconv=1
fi
case $cli in /cygdrive/*) noconv=1 ;; esac
if [ -n "$noconv" ]; then
  # cygpath cuts a non-ASCII path short under a C locale, and a cut path must never reach Python.
  if cp=$(abspath cygpath) && w=$(LC_ALL=C.UTF-8 "$cp" -m "$cli" 2>/dev/null) && [ -n "$w" ] && [ -f "$w" ]; then
    wincli=$w
  fi
fi

# The CLI path for the interpreter in "$@": the Windows form only for a native Windows build. A POSIX build under
# MSYS2 or Cygwin gets no conversion from an MSYS exec either, and reads C:/... as a relative path.
cli_for() {
  if [ -n "$wincli" ] && "$@" -c 'import os, sys; sys.exit(os.name != "nt")' >/dev/null 2>&1; then
    printf '%s\n' "$wincli"
  else
    printf '%s\n' "$cli"
  fi
}

for name in python3 python; do
  if p=$(abspath "$name") && ok "$p"; then
    exec "$p" -I "$(cli_for "$p")" "$@"
  fi
done
if p=$(abspath py) && ok "$p" -3; then
  exec "$p" -3 -I "$(cli_for "$p" -3)" "$@"
fi

echo "stackfoundry: Python 3.11 or newer is required (tried python3, python, py -3 at absolute paths on PATH)." >&2
# As a hook, a missing Python must never block the session: exit 0 with no opinion. Cursor blocks on empty output,
# so it gets an explicit allow; the CLI's own callers see the message and 127.
if [ "${1:-}" = "guard" ]; then
  case " $* " in *" cursor "*|*"--client=cursor"*) echo '{"permission": "allow"}' ;; esac
  exit 0
fi
exit 127
