#!/usr/bin/env bash
# Build a relocatable nginx: glibc dynamic, everything else static, OpenSSL embedded.
# Designed to run inside an openEuler container so the glibc symbol floor is fixed by the base image.
set -euo pipefail

NGINX_VERSION="${NGINX_VERSION:?NGINX_VERSION is required}"
OPENSSL_VERSION="${OPENSSL_VERSION:?OPENSSL_VERSION is required}"
GLIBC_BASE="${GLIBC_BASE:-$(ldd --version | head -n1 | grep -o "[0-9]\+\.[0-9]\+$")}"
PROFILE="${PROFILE:-standard}"
NGINX_PREFIX="${NGINX_PREFIX:-/opt/nginx}"
WORK_DIR="${WORK_DIR:-/build}"
OUTPUT_DIR="${OUTPUT_DIR:-/out}"
SRC_REPO="${SRC_REPO:-/src}"

log() { printf "\n[%s] %s\n" "$(date -u +%H:%M:%S)" "$*"; }
die() { printf "\nERROR: %s\n" "$*" >&2; exit 1; }

case "$(uname -m)" in
  aarch64|arm64) ARCH=arm64 ;;
  x86_64|amd64)  ARCH=x86_64 ;;
  *) die "unsupported architecture: $(uname -m)" ;;
esac

log "nginx ${NGINX_VERSION} / openssl ${OPENSSL_VERSION} / glibc ${GLIBC_BASE} / ${ARCH} / profile ${PROFILE}"

# ---------------------------------------------------------------- toolchain check
# Normally the toolchain image (ghcr.io/<owner>/openeuler-nginx-build-env:...)
# already provides everything. INSTALL_DEPS=1 is the escape hatch: install into
# whatever openEuler base you are running on instead of relying on the image.
if [ "${INSTALL_DEPS:-0}" = "1" ]; then
  log "installing build dependencies into current environment"
  dnf install -y --setopt=install_weak_deps=False --setopt=tsflags=nodocs \
    --setopt=max_parallel_downloads=10 \
    --disablerepo="*debuginfo*" --disablerepo="*source*" \
    gcc make tar gzip curl ca-certificates gnupg2 \
    perl perl-IPC-Cmd binutils file findutils diffutils which procps-ng \
    pcre2-devel zlib-devel glibc-devel libxcrypt-devel >/dev/null
fi

for tool in gcc make perl objdump readelf file strip; do
  command -v "$tool" >/dev/null 2>&1 || die "toolchain is missing $tool (wrong image, or pass INSTALL_DEPS=1)"
done

# Static archives ship inside the *-devel packages on openEuler, not in separate -static packages.
for lib in /usr/lib64/libpcre2-8.a /usr/lib64/libz.a /lib64/libcrypt.a /usr/lib64/libc.a; do
  [ -f "$lib" ] || die "missing static archive: $lib"
done


# Record the actual toolchain versions so BUILD_INFO is truthful even on a fallback run.
TOOLCHAIN_GCC="$(gcc -dumpfullversion 2>/dev/null || gcc -dumpversion)"
TOOLCHAIN_GLIBC="$(ldd --version | head -n1 | grep -o "[0-9]\+\.[0-9]\+$" || true)"
TOOLCHAIN_BINUTILS="$(objdump --version | head -n1 | grep -o "[0-9]\+\.[0-9]\+\(\.[0-9]\+\)\?" | head -n1 || true)"

# ---------------------------------------------------------------- sources
mkdir -p "$WORK_DIR"
cd "$WORK_DIR"

fetch() {
  [ -s "$2" ] && return 0
  log "fetch $2"
  curl -fsSL --retry 3 --retry-delay 2 -o "$2.part" "$1"
  mv "$2.part" "$2"
}

NGINX_TAR="nginx-${NGINX_VERSION}.tar.gz"
OPENSSL_TAR="openssl-${OPENSSL_VERSION}.tar.gz"

# nginx releases are signed by the maintainer on duty, so import every key
# published on https://nginx.org/en/pgp_keys.html plus the package signing key.
NGINX_KEYS=(arut.key pluknet.key sb.key thresh.key sai.key nginx_signing.key)

fetch "https://nginx.org/download/${NGINX_TAR}" "$NGINX_TAR"
fetch "https://nginx.org/download/${NGINX_TAR}.asc" "${NGINX_TAR}.asc"
for key in "${NGINX_KEYS[@]}"; do
  fetch "https://nginx.org/keys/${key}" "$key"
done

log "verifying nginx signature"
gpg --batch --import "${NGINX_KEYS[@]}" || die "cannot import nginx signing keys"
gpg --batch --verify "${NGINX_TAR}.asc" "$NGINX_TAR" || die "nginx signature verification failed"

fetch "https://github.com/openssl/openssl/releases/download/openssl-${OPENSSL_VERSION}/${OPENSSL_TAR}" "$OPENSSL_TAR"
fetch "https://github.com/openssl/openssl/releases/download/openssl-${OPENSSL_VERSION}/${OPENSSL_TAR}.sha256" "${OPENSSL_TAR}.sha256"

log "verifying openssl checksum"
EXPECTED="$(cut -d " " -f1 "${OPENSSL_TAR}.sha256")"
ACTUAL="$(sha256sum "$OPENSSL_TAR" | cut -d " " -f1)"
[ "$EXPECTED" = "$ACTUAL" ] || die "openssl checksum mismatch: expected $EXPECTED got $ACTUAL"

rm -rf "nginx-${NGINX_VERSION}" "openssl-${OPENSSL_VERSION}"
tar xf "$NGINX_TAR"
tar xf "$OPENSSL_TAR"

# ---------------------------------------------------------------- link flags
# --as-needed drops the shared .so that nginx appends after our explicit .a files.
LD_OPT="-static-libgcc -Wl,--as-needed -Wl,-L/lib64 -Wl,-L/usr/lib64 \
-Wl,-l:libpcre2-8.a -Wl,-l:libz.a -Wl,-l:libcrypt.a -Wl,-z,relro -Wl,-z,now"
CC_OPT="-O2 -fstack-protector-strong -pipe"

case "$PROFILE" in
  minimal)
    MODULES=(--with-http_ssl_module)
    ;;
  standard)
    MODULES=(--with-http_ssl_module --with-http_v2_module --with-http_realip_module
             --with-http_stub_status_module --with-http_gzip_static_module
             --with-stream --with-stream_ssl_module --with-stream_realip_module
             --with-threads)
    ;;
  full)
    MODULES=(--with-http_ssl_module --with-http_v2_module --with-http_v3_module
             --with-http_realip_module --with-http_stub_status_module
             --with-http_gzip_static_module --with-http_secure_link_module
             --with-http_sub_module --with-http_auth_request_module
             --with-http_dav_module --with-http_slice_module
             --with-stream --with-stream_ssl_module --with-stream_realip_module
             --with-stream_ssl_preread_module --with-threads)
    ;;
  *) die "unknown PROFILE: $PROFILE (minimal|standard|full)" ;;
esac

# http/3 needs an OpenSSL >= 1.1.1 at build time.
case " ${MODULES[*]} " in
  *" --with-http_v3_module "*)
    V3_MAJOR="${OPENSSL_VERSION%%.*}"
    V3_MINOR="$(printf "%s" "$OPENSSL_VERSION" | cut -d. -f2)"
    if [ "$V3_MAJOR" -lt 1 ] || { [ "$V3_MAJOR" -eq 1 ] && [ "$V3_MINOR" -lt 1 ]; }; then
      die "profile full needs OpenSSL >= 1.1.1 for --with-http_v3_module (got ${OPENSSL_VERSION})"
    fi
    ;;
esac

# ---------------------------------------------------------------- build
cd "$WORK_DIR/nginx-${NGINX_VERSION}"
log "configure"
./configure \
  --prefix="$NGINX_PREFIX" \
  --with-cc-opt="$CC_OPT" \
  --with-ld-opt="$LD_OPT" \
  --with-openssl="$WORK_DIR/openssl-${OPENSSL_VERSION}" \
  "${MODULES[@]}"

log "make -j$(nproc)"
make -j"$(nproc)"

BIN="objs/nginx"
[ -f "$BIN" ] || die "build produced no binary: $BIN"

# ---------------------------------------------------------------- verify
EXPECT_OPENSSL="$OPENSSL_VERSION" bash "${SRC_REPO}/scripts/verify.sh" binary "$BIN" "$GLIBC_BASE" "$ARCH"

# ---------------------------------------------------------------- package
log "packaging"
STAGE="$WORK_DIR/stage"
rm -rf "$STAGE"
make install DESTDIR="$STAGE" >/dev/null

PKG="nginx-${NGINX_VERSION}-openssl${OPENSSL_VERSION}-glibc${GLIBC_BASE}-linux-${ARCH}"
DEST="$STAGE/${PKG}"
[ -d "$STAGE${NGINX_PREFIX}" ] || die "make install did not create $STAGE${NGINX_PREFIX}"
mv "$STAGE${NGINX_PREFIX}" "$DEST"
rm -rf "$STAGE/opt"

mkdir -p "$DEST/logs" "$DEST/ssl" \
         "$DEST/temp/client_body_temp" "$DEST/temp/proxy_temp" \
         "$DEST/temp/fastcgi_temp" "$DEST/temp/uwsgi_temp" "$DEST/temp/scgi_temp"

if [ "${STRIP:-true}" = "true" ]; then strip --strip-unneeded "$DEST/sbin/nginx"; fi

# relocatable default config: relative paths, unprivileged ports
cp "${SRC_REPO}/conf/nginx.conf" "$DEST/conf/nginx.conf"

# license notices (MIT for the scripts, nginx BSD-2-Clause, OpenSSL Apache-2.0)
cp "${SRC_REPO}/LICENSE" "$DEST/LICENSE"
if [ -f "$WORK_DIR/nginx-${NGINX_VERSION}/LICENSE" ]; then
  cp "$WORK_DIR/nginx-${NGINX_VERSION}/LICENSE" "$DEST/LICENSE.nginx"
fi
if [ -f "$WORK_DIR/openssl-${OPENSSL_VERSION}/LICENSE.txt" ]; then
  cp "$WORK_DIR/openssl-${OPENSSL_VERSION}/LICENSE.txt" "$DEST/LICENSE.openssl"
fi

{
  echo "package=${PKG}"
  echo "build_time=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "nginx_version=${NGINX_VERSION}"
  echo "openssl_version=${OPENSSL_VERSION}"
  echo "glibc_base=${GLIBC_BASE}"
  echo "profile=${PROFILE}"
  echo "arch=${ARCH}"
  echo "kernel=$(uname -r)"
  echo "build_base=${BUILD_BASE_NAME:-unknown}"
  echo "toolchain_image=${TOOLCHAIN_IMAGE:-none}"
  echo "toolchain_gcc=${TOOLCHAIN_GCC:-unknown}"
  echo "toolchain_glibc=${TOOLCHAIN_GLIBC:-unknown}"
  echo "toolchain_binutils=${TOOLCHAIN_BINUTILS:-unknown}"
  echo "prefix=${NGINX_PREFIX}"
  echo
  echo "--- file ---"
  file "$DEST/sbin/nginx"
  echo "--- needed ---"
  readelf -d "$DEST/sbin/nginx" | grep NEEDED || true
  echo "--- glibc floor ---"
  objdump -T "$DEST/sbin/nginx" | grep -o "GLIBC_[0-9.]*" | sort -V | uniq | tail -1 || true
  echo "--- nginx -V ---"
  "$DEST/sbin/nginx" -V 2>&1 || true
  echo "--- sha256 ---"
  sha256sum "$DEST/sbin/nginx"
} > "$DEST/BUILD_INFO.txt"

mkdir -p "$OUTPUT_DIR"
cd "$STAGE"
tar czf "${OUTPUT_DIR}/${PKG}.tar.gz" "$PKG"
cd "$OUTPUT_DIR"
sha256sum "${PKG}.tar.gz" > "${PKG}.tar.gz.sha256"

log "artifact: ${OUTPUT_DIR}/${PKG}.tar.gz"
cat "$DEST/BUILD_INFO.txt"