# nginx-openeuler-build

基于 **openEuler** 基座构建的 **非官方、可重定位（免安装、免 root）nginx 二进制包**，支持 Linux `arm64` 与 `x86_64`。

> 本仓库只面向 openEuler 系（BC-Linux、麒麟、麒麟信安、浪潮云启、UOS 欧拉版等）。
> 其它基座（Anolis、OpenCloudOS 等）后续会另开仓库，不混在本仓库里。

## 解决什么问题

国产化 / 信创环境里的 openEuler 系发行版通常自带较老的 nginx（1.16 / 1.21 / 1.24），
想升级修 CVE 要么等厂商发布新包，要么自己搭 ARM 编译环境从源码编译。

本项目把两件事都交给 GitHub Actions：

1. **构建镜像**：在 openEuler 官方镜像基础上预装编译工具链，发布到 GHCR；
2. **构建 nginx**：在对应工具链镜像里编译，产出可解压即用的 nginx 包。

产物不需要 root、不需要包管理器、不写入系统目录，普通用户解压就能跑。

## 产物特点

| 项目 | 说明 |
| --- | --- |
| 链接方式 | **glibc 动态链接，其余依赖全部静态链接** |
| OpenSSL | 源码编译后静态嵌入二进制（不是系统 libssl） |
| pcre2 / zlib / libcrypt | 静态链接 |
| 包形态 | 一个 tar.gz，所有运行时路径相对 `-p` 前缀 |
| 权限要求 | **无需 root**，任意用户可运行 |
| 默认端口 | 8080（配置中附带了注释掉的 8443 TLS 示例） |

只对 glibc 保持动态是有意取舍：glibc 全静态会破坏 DNS/NSS 解析（如 `getpwnam` 失效），
所以只把 glibc 留在动态侧，其余全部打进包内；代价是产物绑定一个 **glibc 符号下限**。

## 选择哪个包

每次发布按 **glibc 基线 × 架构** 各出一份包，按目标机最老的 glibc 版本选：

| glibc 基线 | 构建基座 | 可运行于（glibc 相同或更新） | 状态 |
| --- | --- | --- | --- |
| **2.34** | openEuler 22.03 LTS SP4 | BC-Linux 22.10、InLinux 23.12、FusionOS 22、TDOS、openEuler 22.03 等 | ready |
| **2.38** | openEuler 24.03 LTS SP4 | BC-Linux v25、麒麟 V11、PrimusOS、openEuler 24.03 等 | ready |
| **2.28** | openEuler 20.03 LTS SP4 | 麒麟 V10 系列、红旗 8.1、openEuler 20.03 等老系统 | planned（gcc 7.3 实验待验证） |

**经验法则：某份包可以在任何 glibc 版本 ≥ 其基线的系统上运行。**
拿不准时选你的机群里最老的那个基线对应的包，它对更新系统同样有效。

## 包名与目录

包名只描述运行时契约，不带 `openeuler`（避免暗示只能在 openEuler 上跑），
`linux` 用来标明目标平台。顺序为：nginx 版本 → OpenSSL 版本 → glibc 版本 → 平台 → 架构。

```
nginx-1.30.9-openssl3.5.10-glibc2.34-linux-arm64.tar.gz
        ^nginx    ^openssl    ^glibc    ^os    ^arch
```

解压后的目录结构：

```
nginx-1.30.9-openssl3.5.10-glibc2.34-linux-arm64/
├── sbin/nginx                 # 可执行文件
├── conf/nginx.conf            # 默认配置（8080 端口，全部相对路径）
├── conf/mime.types 等         # nginx 自带配置片段
├── html/                      # 默认欢迎页 / 50x 页面
├── logs/  temp/  ssl/         # 日志、临时目录、证书目录
├── BUILD_INFO.txt             # 构建信息（版本、工具链、glibc 下限、nginx -V 等）
└── LICENSE  LICENSE.nginx  LICENSE.openssl
```

## 安装与运行（无需 root）

```bash
sha256sum --check SHA256SUMS
tar xzf nginx-1.30.9-openssl3.5.10-glibc2.34-linux-arm64.tar.gz
cd nginx-1.30.9-openssl3.5.10-glibc2.34-linux-arm64

./sbin/nginx -p "$PWD/" -c conf/nginx.conf -t    # 检查配置
./sbin/nginx -p "$PWD/" -c conf/nginx.conf       # 启动
curl http://127.0.0.1:8080/                      # 应返回欢迎页
./sbin/nginx -p "$PWD/" -c conf/nginx.conf -s quit  # 优雅停止
```

`-p "$PWD/"` 是可重定位的关键：配置中的 `logs/`、`temp/`、`html/`、`ssl/` 等相对路径
都会解析到你解压的目录下，不会写到目录之外。

**后台常驻（systemd、supervisor、启动脚本等）不在本项目范围内**，
包内不附带任何服务管理脚本，请按自己的运维环境处理。

## 构建镜像

构建环境本身也是一个独立发布的产物，放在 GHCR 上（公开，可匿名拉取）：

```
ghcr.io/<owner>/openeuler-nginx-build-env:22.03-lts-glibc2.34-arm64
ghcr.io/<owner>/openeuler-nginx-build-env:22.03-lts-glibc2.34-x86_64
ghcr.io/<owner>/openeuler-nginx-build-env:24.03-lts-glibc2.38-arm64
ghcr.io/<owner>/openeuler-nginx-build-env:24.03-lts-glibc2.38-x86_64
```

- tag 组成：**openEuler LTS 版本线 - glibc 基线 - 架构**。
- **没有 `latest`，没有多架构合并 tag**，每个 tag 只对应一个平台。
- tag 写的是 LTS 版本线（如 `24.03-lts`），底层 `FROM` 固定用最新的 SP4 镜像
  （`openeuler/openeuler:22.03-lts-sp4` / `24.03-lts-sp4`）以获取工具链更新；
  `image.yml` 会解析并记录基础镜像 digest，标签里也能看到。
- 镜像只装编译工具链（gcc、binutils、perl、pcre2/zlib/glibc/libxcrypt 的 devel 包等），
  **不包含 OpenSSL**：OpenSSL 由 nginx 构建阶段源码编译嵌入，OpenSSL 出 CVE 不需要重建镜像。
- 构建镜像会自检：`pcre2 / zlib / libcrypt / glibc` 的 `.a` 静态归档必须存在（openEuler 上这些由
  `*-devel` 包提供，并不存在 `pcre2-static` 之类的独立包）。

`image.yml` 在推送到 `main` 且改动涉及 `docker/`、`config/bases.tsv`、`scripts/matrix.py`
或 `image.yml` 自身时自动构建，也可以手动触发（可按 glibc / 架构筛选）。
[bases.tsv](config/bases.tsv) 是唯一事实来源；标为 `planned` 的行不会随 `all` 构建，只能显式指定。

> 首次推送镜像后，请到 GitHub Packages 设置里确认 `openeuler-nginx-build-env` 的可见性为 **Public**，
> 否则匿名拉取和跨仓库调用都无法读取。

## 自己构建

### 方式一：Fork 后运行 Actions

不需要有自己的 ARM 机器：公开仓库可直接使用 GitHub 托管的 `ubuntu-24.04-arm` runner 原生编译。

1. Fork 本仓库；
2. 手动触发 **Build toolchain images**（`image.yml`），先构建你自己名下的工具链镜像；
3. 手动触发 **Build nginx**（`build.yml`），填版本 / glibc / 架构等参数；
4. 在 Actions 的 artifacts 或 **Release** 工作流里取包。

不想等镜像构建时，可在 `Build nginx` 里勾选 `install_deps`，让构建脚本直接在官方基座镜像里装依赖（较慢的回退路径）。

### 方式二：在其他仓库里复用 workflow

```yaml
permissions:
  contents: read
  packages: read
jobs:
  nginx:
    uses: <owner>/nginx-openeuler-build/.github/workflows/build.yml@main
    with:
      nginx_version: "1.30.9"
      openssl_version: "3.5.10"
      glibc_base: "2.34"
      profile: "standard"
      arch: "arm64"
      # 从其他仓库调用时必填：本项目的 owner（工具链镜像在它名下的 GHCR 里）
      toolchain_owner: "<owner>"
```

被调用的 workflow 会显式检出 `nginx-openeuler-build` 仓库的脚本与配置，
并在对应工具链镜像里执行构建；解析出的镜像 digest 会写进 `BUILD_INFO.txt`。

### 输入参数

| 输入 | 默认值 | 说明 |
| --- | --- | --- |
| `nginx_version` | `1.30.9` | nginx 版本（对应 nginx.org/download 的 tag） |
| `openssl_version` | `3.5.10` | OpenSSL 版本（对应 openssl GitHub Releases 的 tag） |
| `glibc_base` | `all` | `all`（仅 ready 行）、`2.28`、`2.34`、`2.38` |
| `profile` | `standard` | `minimal`、`standard`、`full` |
| `arch` | `all` | `all`、`arm64`、`x86_64` |
| `strip` | `true` | 是否 strip 二进制（仅在 `workflow_call` 中提供） |
| `install_deps` | `false` | 绕过工具链镜像，在基座镜像里现场安装依赖（慢回退） |
| `toolchain_owner` | 当前仓库 owner | 工具链镜像所属的 GitHub 用户/组织；跨仓库调用时需显式指定 |
| `toolkit_ref` | `main` | 复用 workflow 时检出的 `nginx-openeuler-build` 脚本所在 git ref |

### 模块档位（profile）

| profile | 额外启用的模块 |
| --- | --- |
| `minimal` | `http_ssl` |
| `standard` | ssl、http2、realip、stub_status、gzip_static、stream（+ssl、realip）、threads |
| `full` | standard + http3、secure_link、sub、auth_request、dav、slice、stream ssl_preread |

### 本地构建

需要容器运行时；arm64 产物需要原生 ARM 主机或带 binfmt/QEMU 的环境：

```bash
docker run --rm \
  -v "$PWD:/src:ro" -v "$PWD/out:/out" -v "$PWD/build:/build" \
  -e NGINX_VERSION=1.30.9 -e OPENSSL_VERSION=3.5.10 \
  -e GLIBC_BASE=2.34 -e PROFILE=standard -e SRC_REPO=/src \
  ghcr.io/<owner>/openeuler-nginx-build-env:22.03-lts-glibc2.34-<arch> \
  bash /src/scripts/build.sh
```

从零构建工具链镜像：

```bash
docker build -f docker/Dockerfile.toolchain \
  --build-arg BASE_IMAGE=openeuler/openeuler:24.03-lts-sp4 \
  --build-arg GLIBC_BASE=2.38 --build-arg OE_RELEASE=24.03-lts \
  -t openeuler-nginx-build-env:local .
```

## 构建时做了什么验证

每次构建都要通过以下检查才会产出/发布：

1. **静态断言**（[verify.sh](scripts/verify.sh)）：
   - 架构与 `file` 输出一致；
   - 存在 `PT_INTERP`（确实是 glibc 动态构建）；
   - 从二进制符号里提取最高 `GLIBC_x.y` 版本，不得高于基座 glibc；
   - `NEEDED` 只允许 glibc 系列库，`libssl / libcrypto / libpcre2 / libz / libcrypt` 不得动态链接；
   - `nginx -V` 报告的 OpenSSL 版本与输入一致。
2. **运行时冒烟**（[verify.sh](scripts/verify.sh)）：在临时目录解压，`nginx -t` → 启动 → `curl` 校验返回欢迎页 → 优雅停止并确认进程退出。
3. **溯源信息**：Release 附带 `SHA256SUMS` 和 SLSA 构建溯源证明；每个包内 `BUILD_INFO.txt` 记录 nginx/OpenSSL 版本、glibc 基线、工具链镜像 digest、gcc / binutils / glibc 版本及 `nginx -V` 输出。
4. **许可证文件**：包内附带本项目 MIT 许可证、nginx 的 `LICENSE` 与 OpenSSL 的 `LICENSE.txt`。

## 关于安全更新

`build.yml` 带有每周一次的定时构建，默认**只是按当前的默认版本重编**（当前为 nginx 1.30.9 / OpenSSL 3.5.10），
**尚不会自动检测或升级新的上游版本**。上游发布新版本或高危 CVE 修复时，需要手动填写新的 `nginx_version` / `openssl_version` 触发构建或更新默认值。

因为 OpenSSL 是嵌入在二进制里的，OpenSSL 的 CVE 通过产出一个新包解决，不依赖系统 `openssl-libs` 的更新进度。

## 非官方声明

本项目是非官方构建，与 F5, Inc. 及任何 Linux 发行版厂商无关联，也未获得其背书或支持。nginx 是 F5, Inc. 的商标。

## 许可证

本仓库脚本采用 MIT 许可证；nginx 本身为 BSD-2-Clause，OpenSSL 为 Apache-2.0。