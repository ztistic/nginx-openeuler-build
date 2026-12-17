# nginx-openeuler-build

本项目使用 GitHub Actions 构建适用于 openEuler 系发行版的 nginx 二进制包。在本地没有对应构建环境（如 ARM64 机器或完整编译工具链）时，可通过 GitHub 托管的 runner 完成编译。产物为非官方、可重定位的 nginx 包，支持 Linux `arm64` 与 `x86_64`，可由普通用户权限运行。

## 工作方式

构建分为两个阶段：

1. **工具链镜像**：以 openEuler 官方镜像为基础预装编译依赖，发布为 `openeuler-nginx-build-env` 到 GHCR；
2. **nginx 构建**：`arm64` 使用 `ubuntu-24.04-arm`、`x86_64` 使用 `ubuntu-24.04` 的 GitHub 托管 runner，在对应的工具链镜像中编译并打包。

产物解压后可由普通用户权限运行。

## 产物特点

| 项目 | 说明 |
| --- | --- |
| 链接方式 | glibc 动态链接，其余依赖静态链接 |
| OpenSSL | 从源码编译并静态嵌入二进制 |
| pcre2 / zlib / libcrypt | 静态链接 |
| 包形态 | 一个 tar.gz 压缩包 |
| 权限要求 | 无需 root |
| 默认配置 | 8080 端口（包含注释状态的 8443 TLS 示例） |

glibc 采用动态链接，产物依赖目标系统的 glibc 版本，存在对应的 **glibc 符号版本下限**；OpenSSL、pcre2、zlib、libcrypt 均静态链接进二进制。

## 选择哪个包

每次发布按 **glibc 基线 × 架构** 各提供一份包。选择时参考目标系统的最低 glibc 版本：

| glibc 基线 | 构建基座 | 适用环境（glibc ≥ 基线） |
| --- | --- | --- |
| **2.34** | openEuler 22.03 LTS SP4 | openEuler 22.03 LTS 及基于该版本的衍生发行版 |
| **2.38** | openEuler 24.03 LTS SP4 | openEuler 24.03 LTS 及基于该版本的衍生发行版 |

适用于 glibc 版本不低于所选基线的 openEuler 系环境。

## 包名与目录

包名包含 nginx 版本、OpenSSL 版本、glibc 版本、目标平台和架构，顺序为：nginx 版本 → OpenSSL 版本 → glibc 版本 → 平台 → 架构。

```
nginx-1.30.9-openssl3.5.10-glibc2.34-linux-arm64.tar.gz
        ^nginx    ^openssl    ^glibc    ^os    ^arch
```

解压后的目录结构：

```
nginx-1.30.9-openssl3.5.10-glibc2.34-linux-arm64/
├── sbin/nginx                 # 可执行文件
├── conf/nginx.conf            # 默认配置（8080 端口）
├── conf/mime.types 等         # nginx 配置片段
├── html/                      # 默认首页 / 50x 页面
├── logs/  temp/  ssl/         # 日志、临时目录、证书目录
├── BUILD_INFO.txt             # 构建信息（版本、工具链、glibc 下限、nginx -V 等）
└── LICENSE  LICENSE.nginx  LICENSE.openssl
```

## 安装与运行

```bash
sha256sum --check nginx-1.30.9-openssl3.5.10-glibc2.34-linux-arm64.tar.gz.sha256
tar xzf nginx-1.30.9-openssl3.5.10-glibc2.34-linux-arm64.tar.gz
cd nginx-1.30.9-openssl3.5.10-glibc2.34-linux-arm64

./sbin/nginx -p "$PWD/" -c conf/nginx.conf -t      # 检查配置
./sbin/nginx -p "$PWD/" -c conf/nginx.conf         # 启动
curl http://127.0.0.1:8080/                        # 检查 HTTP 响应
./sbin/nginx -p "$PWD/" -c conf/nginx.conf -s quit # 停止
```


## 工具链镜像

构建环境镜像单独发布在 GHCR 上（公开）：

```
ghcr.io/<owner>/openeuler-nginx-build-env:22.03-lts-glibc2.34-arm64
ghcr.io/<owner>/openeuler-nginx-build-env:22.03-lts-glibc2.34-x86_64
ghcr.io/<owner>/openeuler-nginx-build-env:24.03-lts-glibc2.38-arm64
ghcr.io/<owner>/openeuler-nginx-build-env:24.03-lts-glibc2.38-x86_64
```

- tag 组成：openEuler LTS 版本线 - glibc 基线 - 架构。
- 每个 tag 对应单一平台；镜像的 tag 列表见上。
- tag 使用 LTS 版本线（如 `24.03-lts`），`FROM` 固定使用对应的 SP4 镜像（`openeuler/openeuler:22.03-lts-sp4` / `24.03-lts-sp4`）。`image.yml` 解析基础镜像 digest，并在镜像 label 中记录。
- 镜像包含编译工具链（gcc、binutils、perl 以及 pcre2/zlib/glibc/libxcrypt 的 devel 包等）。OpenSSL 在 nginx 构建阶段从源码编译并嵌入二进制。
- 镜像构建时会检查 `pcre2 / zlib / libcrypt / glibc` 的 `.a` 静态归档是否存在。在 openEuler 中这些文件由 `*-devel` 包提供。

`image.yml` 在 push 到 `main` 且改动路径涉及以下文件时自动运行：`docker/Dockerfile.toolchain`、`config/bases.tsv`、`scripts/matrix.py`、`.github/workflows/image.yml`。也可通过 `workflow_dispatch` 手动触发，并按 `glibc_base` 与 `arch` 筛选。`config/bases.tsv` 记录当前可构建的 openEuler 版本与 glibc 基线。

### 测试环境镜像

`openeuler-nginx-test-env` 提供运行 nginx-tests 测试套件的环境，tag 与构建环境镜像一致：

```
ghcr.io/<owner>/openeuler-nginx-test-env:22.03-lts-glibc2.34-arm64
ghcr.io/<owner>/openeuler-nginx-test-env:22.03-lts-glibc2.34-x86_64
ghcr.io/<owner>/openeuler-nginx-test-env:24.03-lts-glibc2.38-arm64
ghcr.io/<owner>/openeuler-nginx-test-env:24.03-lts-glibc2.38-x86_64
```

- 镜像包含 Perl 测试栈（`prove`、`Test::More`、`IO::Socket::SSL`、`JSON::PP` 等）与 `nginx/nginx-tests` 源码，源码提交记录在 `/opt/nginx-tests/COMMIT`。
- 镜像构建时校验上述模块可用；`perl-FCGI` 来自 everything 仓库，缺失时镜像仍可构建，对应的 fastcgi 测试会跳过。
- 由 `testenv.yml` 构建：push 到 `main` 且改动 `docker/Dockerfile.testenv`、`config/bases.tsv`、`scripts/matrix.py`、`.github/workflows/testenv.yml` 时自动运行，也可手动触发。

## 自行构建

### 方式一：Fork 后运行 Actions

公开仓库可使用 GitHub 托管的 `ubuntu-24.04-arm` runner 编译 arm64 产物。

1. Fork 本仓库；
2. 手动运行 **Build toolchain images**（`image.yml`），构建自己名下的工具链镜像；
3. 手动运行 **Build nginx**（`build.yml`），填写版本、glibc 基线、架构等参数；
4. 在 Actions 的 artifacts 或 **Release** 工作流中获取产物。

### 输入参数

| 输入 | 默认值 | 说明 |
| --- | --- | --- |
| `nginx_version` | `1.30.9` | nginx 版本（对应 nginx.org/download 的 tag） |
| `openssl_version` | `3.5.10` | OpenSSL 版本（对应 openssl GitHub Releases 的 tag） |
| `glibc_base` | `all` | 下拉选择：`all`（`config/bases.tsv` 中全部 `ready` 行）、`2.34`、`2.38` |
| `profile` | `standard` | 下拉选择：`minimal`、`standard`、`full` |
| `arch` | `all` | 下拉选择：`all`（两种架构）、`arm64`、`x86_64` |
| `strip` | `true` | 是否 strip 二进制；取消勾选可保留符号信息 |

### 模块档位（profile）

| profile | 额外启用的模块 |
| --- | --- |
| `minimal` | `http_ssl` |
| `standard` | ssl、http2、realip、stub_status、gzip_static、stream（+ssl、realip）、threads |
| `full` | standard + http3、secure_link、sub、auth_request、dav、slice、stream ssl_preread |

### 本地构建

需要容器运行时；构建 arm64 产物需要原生 ARM 主机或支持 binfmt/QEMU 的环境：

```bash
docker run --rm \
  -v "$PWD:/src:ro" -v "$PWD/out:/out" -v "$PWD/build:/build" \
  -e NGINX_VERSION=1.30.9 -e OPENSSL_VERSION=3.5.10 \
  -e GLIBC_BASE=2.34 -e PROFILE=standard -e SRC_REPO=/src \
  ghcr.io/<owner>/openeuler-nginx-build-env:22.03-lts-glibc2.34-<arch> \
  bash /src/scripts/build.sh
```

从源码构建工具链镜像：

```bash
docker build -f docker/Dockerfile.toolchain \
  --build-arg BASE_IMAGE=openeuler/openeuler:24.03-lts-sp4 \
  --build-arg GLIBC_BASE=2.38 --build-arg OE_RELEASE=24.03-lts \
  -t openeuler-nginx-build-env:local .
```

## 构建检查

构建流程执行以下检查：

1. **源码校验**：使用 nginx.org 公布的维护者 PGP 公钥验证 nginx 源码包；使用官方 sha256 文件校验 OpenSSL 源码包。
2. **二进制静态检查**（[verify.sh](scripts/verify.sh)）：
   - 架构与 `file` 输出一致；
   - 存在 `PT_INTERP`（动态链接的 glibc 可执行文件）；
   - 二进制引用的最高 `GLIBC_x.y` 版本不高于基座 glibc；
   - `NEEDED` 仅允许 glibc 系列库；`libssl`、`libcrypto`、`libpcre2`、`libz`、`libcrypt` 不得作为动态依赖；
   - `nginx -V` 报告的 OpenSSL 版本与输入一致。
3. **运行时冒烟测试**（[verify.sh](scripts/verify.sh)）：在临时目录解压后执行 `nginx -t`，启动进程，`curl` 检查响应，随后停止并检查进程是否退出。
4. **构建信息与许可**：`BUILD_INFO.txt` 记录 nginx/OpenSSL 版本、glibc 基线、工具链镜像 digest、gcc/binutils/glibc 版本及 `nginx -V` 输出。包内包含本仓库 MIT 许可证、nginx 的 `LICENSE` 和 OpenSSL 的 `LICENSE.txt`。每个二进制包附带同名 `.tar.gz.sha256` 校验文件；Release 中包含 SLSA 构建溯源证明。
5. **nginx-tests**：`.github/workflows/test.yml` 在 `openeuler-nginx-test-env` 镜像中运行 `nginx/nginx-tests` 套件，按 `config/bases.tsv` 展开 glibc 基线 × 架构的全部组合，每个组合使用对应的测试镜像并下载对应的构建产物。运行前从 `nginx-tests` 的 `master` 拉取最新测试代码（拉取失败时使用镜像内副本），以普通用户身份逐个文件运行（同时最多运行两个测试文件）。Job Summary 记录测试镜像及其 digest、测试代码的 commit，以及通过、失败、跳过的文件与断言数；各测试文件的 TAP 输出作为 artifact 归档。`rc.yml` 与 `release.yml` 在构建与发布之间运行该工作流，任一组合出现失败文件或失败断言，或通过文件数低于 300 时，测试作业失败且不发布；`ci.yml` 的冒烟构建以仅报告模式运行同一工作流，不因测试失败中断 CI。发布时，`scripts/test_report.py` 读取各组合的 TAP 日志与 `metadata.env`，生成 Release/RC 说明正文（版本与构建信息、下载与校验、测试方式、各组合明细与 Actions 运行链接），并为每个组合生成 `REPORT.md`；四个测试报告打包为 `tests-report-nginx-<nginx版本>-openssl<OpenSSL版本>-glibc<glibc基线>-linux-<架构>.tar.gz`（每个报告包配同名 `.tar.gz.sha256`）附在 Release 资产中，压缩包顶层目录与压缩包同名。

## 上游版本检测与 RC 构建

`rc.yml` 每天北京时间 01:24（UTC 17:24）检查上游版本，检测到新组合时构建、运行 nginx-tests，并发布预发布版本（prerelease）。

| 来源 | 取用规则 |
| --- | --- |
| nginx | <https://nginx.org/en/download.html> 中标注 `Stable version` 的版本 |
| OpenSSL | <https://openssl-library.org/source/> 发布表中标注 `[LTS]` 的行 |

两个页面解析失败时工作流直接失败，不会以空版本继续构建。

RC 的 tag 为 `nginx-<nginx版本>-openssl-<openssl版本>-rc`，以 prerelease 形式发布，说明正文包含测试方式与各组合明细，资产附带 4 个二进制包（各配同名 `.tar.gz.sha256`）与 4 个测试报告包 `tests-report-nginx-...tar.gz`（各配同名 `.tar.gz.sha256`）。已存在同名 tag 时跳过构建；手动触发时可用 `force` 强制重建，或用 `nginx_version` / `openssl_version` 指定版本。

发布前在 nginx-tests 工作流中运行全部四个 glibc 基线 × 架构组合的测试，任一组合失败则不发布，构建产物保留在本次 Actions 运行的 artifacts 中。

正式版本不随检测自动发布，需手动运行 `Release` 工作流；发布前同样运行全部组合的 nginx-tests。

OpenSSL 静态链接在二进制中，其版本随新的构建产物更新，与系统 `openssl-libs` 的版本相互独立。

## 非官方声明

本项目是非官方构建，与 F5, Inc. 及任何 Linux 发行版厂商无关联，也未获得其背书或支持。nginx 是 F5, Inc. 的商标。

## 许可证

本仓库脚本采用 MIT 许可证；nginx 为 BSD-2-Clause，OpenSSL 为 Apache-2.0。
