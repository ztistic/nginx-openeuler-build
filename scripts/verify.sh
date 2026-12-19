#!/usr/bin/env bash
# Verify a built nginx binary or an unpacked package.
#
#   binary  <path> <glibc-base> <arch>  Static assertions: architecture,
#                                       PT_INTERP, glibc symbol floor, NEEDED
#                                       whitelist and the embedded OpenSSL
#                                       version reported by nginx -V.
#   runtime <dir> [port]                Smoke test of an unpacked package:
#                                       nginx -t, start on a loopback port,
#                                       curl the index page, stop and confirm
#                                       the process exited.
set -euo pipefail

log() { printf "  %s\n" "$*"; }
die() { printf "\nVERIFY FAILED: %s\n" "$*" >&2; exit 1; }

# Highest GLIBC_x.y symbol version referenced by the binary.
glibc_floor() {
  objdump -T "$1" 2>/dev/null | grep -o "GLIBC_[0-9.]*" | sed "s/^GLIBC_//" | sort -V | uniq | tail -1
}

cmd="${1:?usage: verify.sh binary|runtime ...}"

case "$cmd" in
  binary)
    BIN="${2:?binary path}"
    EXPECT_GLIBC="${3:?expected glibc base}"
    EXPECT_ARCH="${4:?expected arch}"

    [ -f "$BIN" ] || die "binary not found: $BIN"

    FILE_OUT="$(file -b "$BIN")"
    log "file: $FILE_OUT"
    case "$EXPECT_ARCH" in
      arm64)  echo "$FILE_OUT" | grep -qiE "aarch64" || die "expected aarch64, got: $FILE_OUT" ;;
      x86_64) echo "$FILE_OUT" | grep -qiE "x86-64" || die "expected x86-64, got: $FILE_OUT" ;;
    esac

    readelf -l "$BIN" | grep -q "INTERP" || die "no PT_INTERP - this is not the glibc dynamic build we expect"

    FLOOR="$(glibc_floor "$BIN")"
    log "glibc floor: $FLOOR (limit $EXPECT_GLIBC)"
    [ -n "$FLOOR" ] || die "could not determine glibc symbol floor"
    HIGHEST="$(printf "%s\n%s\n" "$FLOOR" "$EXPECT_GLIBC" | sort -V | tail -1)"
    [ "$HIGHEST" = "$EXPECT_GLIBC" ] || die "glibc floor $FLOOR exceeds base $EXPECT_GLIBC"

    NEEDED="$(readelf -d "$BIN" | sed -n "s/.*Shared library: \[\(.*\)\]/\1/p")"
    log "NEEDED: $(printf "%s" "$NEEDED" | tr "\n" " ")"
    [ -n "$NEEDED" ] || die "no NEEDED entries - unexpected for a dynamic build"

    for lib in $NEEDED; do
      case "$lib" in
        libc.so.6|libm.so.6|libdl.so.2|libpthread.so.0|librt.so.1|libresolv.so.2|ld-linux-aarch64.so.1|ld-linux-x86-64.so.2) ;;
        *) die "unexpected dynamic dependency: $lib (only glibc libraries are allowed)" ;;
      esac
    done

    for forbidden in libssl libcrypto libpcre2-8 libz.so libcrypt; do
      if printf "%s" "$NEEDED" | grep -q "$forbidden"; then
        die "$forbidden is dynamically linked but must be static"
      fi
    done

    V="$("$BIN" -V 2>&1)"
    printf "%s\n" "$V" | grep -q "built with OpenSSL" || die "nginx -V does not report OpenSSL"
    if [ -n "${EXPECT_OPENSSL:-}" ]; then
      printf "%s\n" "$V" | grep -q "OpenSSL ${EXPECT_OPENSSL}" || die "embedded OpenSSL is not ${EXPECT_OPENSSL}"
    fi

    log "static checks passed"
    ;;

  runtime)
    DIR="${2:?package directory}"
    PORT="${3:-18080}"
    NGX="$DIR/sbin/nginx"
    [ -x "$NGX" ] || die "nginx not executable: $NGX"

    # Use a copy of the bundled default config with the listen port replaced,
    # so the smoke test does not depend on port 8080 being free.
    SMOKE_CONF="conf/nginx.smoke.conf"
    sed "s/listen[[:space:]]*8080;/listen 127.0.0.1:${PORT};/" "$DIR/conf/nginx.conf" > "$DIR/$SMOKE_CONF"
    grep -q "listen 127.0.0.1:${PORT};" "$DIR/$SMOKE_CONF" || die "failed to set smoke test listen port"

    stop_nginx() { "$NGX" -p "$DIR/" -c "$SMOKE_CONF" -s quit >/dev/null 2>&1 || true; }
    cleanup() { stop_nginx; }
    trap cleanup EXIT

    log "nginx -t"
    "$NGX" -p "$DIR/" -c "$SMOKE_CONF" -t || die "configuration test failed"

    log "start on 127.0.0.1:${PORT}"
    "$NGX" -p "$DIR/" -c "$SMOKE_CONF" || die "failed to start nginx"

    MASTER_PID=""
    for _ in $(seq 1 25); do
      if [ -s "$DIR/logs/nginx.pid" ]; then MASTER_PID="$(tr -d "[:space:]" < "$DIR/logs/nginx.pid")"; break; fi
      sleep 0.2
    done

    ok=0
    for _ in $(seq 1 25); do
      if curl -fsS "http://127.0.0.1:${PORT}/" 2>/dev/null | grep -q "Welcome to nginx"; then ok=1; break; fi
      sleep 0.4
    done
    if [ "$ok" != 1 ]; then
      sed -n "1,80p" "$DIR/logs/error.log" 2>/dev/null || true
      die "http smoke test failed on port ${PORT}"
    fi

    log "stop"
    stop_nginx
    trap - EXIT

    # Wait for shutdown. Two independent signals are accepted: the pid file is
    # removed, or the process is gone / is a zombie (a container PID 1 may not
    # reap the master, and kill -0 still succeeds for zombies).
    is_alive() {
      local state
      state="$(ps -o stat= -p "$1" 2>/dev/null | tr -d "[:space:]")" || return 1
      [ -n "$state" ] || return 1
      case "$state" in
        Z*) return 1 ;;
        *) return 0 ;;
      esac
    }

    STOPPED=0
    for _ in $(seq 1 50); do
      if [ ! -f "$DIR/logs/nginx.pid" ]; then
        STOPPED=1
        break
      fi
      if [ -n "$MASTER_PID" ] && ! is_alive "$MASTER_PID"; then
        STOPPED=1
        break
      fi
      sleep 0.2
    done

    if [ "$STOPPED" != "1" ]; then
      if [ -n "$MASTER_PID" ]; then
        ps -o pid=,ppid=,stat=,cmd= -p "$MASTER_PID" 2>/dev/null || true
      fi
      die "nginx did not stop (pid file still present)"
    fi

    log "runtime checks passed"
    ;;

  *)
    die "unknown mode: $cmd (binary|runtime)"
    ;;
esac