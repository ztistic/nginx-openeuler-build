# nginx-openeuler-build

本项目使用 GitHub Actions 构建适用于 openEuler 系发行版的 nginx 二进制包，并运行 nginx-tests 测试套件验证构建产物。在本地没有对应构建环境（如 ARM64 机器或完整编译工具链）时，可通过 GitHub 托管的 runner 完成编译。产物为非官方、可重定位的 nginx 包，支持 Linux `arm64` 与 `x86_64`，可由普通用户权限运行。

## 工作方式

1. **工具链镜像**：以 openEuler 官方镜像为基础预装编译依赖，发布 `openeuler-nginx-build-env` 到 GHCR；
2. **nginx 构建**：`arm64` 使用 `ubuntu-24.04-arm`、`x86_64` 使用 `ubuntu-24.04` 的 GitHub 托管 runner，在对应的工具链镜像中编译并打包；
3. **测试与发布**：`openeuler-nginx-test-env` 镜像提供 nginx-tests 运行环境。`rc.yml` 每日检测上游版本并自动构建、测试、发布预发布版本；`release.yml` 手动发布正式版本。测试不通过的组合不会发布。

产物解压后可由普通用户权限运行。

## 产物特点

| 项目 | 说明 |
| --- | --- |
| 链接方式 | glibc 动态链接，其余依赖静态链接 |
| OpenSSL | 从源码编译并静态嵌入二进制 |
| pcre2 / zlib / libcrypt | 静态链接 |
| 包形态 | 一个 tar.gz 压缩包，附同名 `.tar.gz.sha256` |
| 权限要求 | 无需 root |
| 默认配置 | 8080 端口（包含注释状态的 8443 TLS 示例） |

glibc 采用动态链接，产物依赖目标系统的 glibc 版本，存在对应的 **glibc 符号版本下限**；OpenSSL、pcre2、zlib、libcrypt 均静态链接进二进制。

## glibc 基线与架构

每次发布按 **glibc 基线 × 架构** 各提供一份包：glibc 基线 2.28 / 2.34 / 2.38，架构 arm64 / x86_64。选择时参考目标系统的最低 glibc 版本：

| glibc 基线 | 构建基座 | 适用环境（glibc ≥ 基线） |
| --- | --- | --- |
| **2.28** | openEuler 20.03 LTS SP4 | openEuler 20.03 LTS 及基于该版本的衍生发行版 |
| **2.34** | openEuler 22.03 LTS SP4 | openEuler 22.03 LTS 及基于该版本的衍生发行版 |
| **2.38** | openEuler 24.03 LTS SP4 | openEuler 24.03 LTS 及基于该版本的衍生发行版 |

适用于 glibc 版本不低于所选基线的 openEuler 系环境。

## 包名与校验

包名包含 nginx 版本、OpenSSL 版本、glibc 基线、目标平台和架构，顺序为：nginx 版本 → OpenSSL 版本 → glibc 基线 → 平台 → 架构。

```text
nginx-1.30.9-openssl3.5.10-glibc2.34-linux-arm64.tar.gz
```

每个二进制包附带一个同名 `.tar.gz.sha256` 校验文件，内容为 `sha256sum` 原生输出的一行 `<hash>  <文件名>`；不生成汇总的 `SHA256SUMS`。例如：

```text
nginx-1.30.9-openssl3.5.10-glibc2.34-linux-arm64.tar.gz.sha256
```

解压后的目录结构：

```text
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

## 镜像

### 工具链镜像（openeuler-nginx-build-env）

构建环境镜像发布在 GHCR 上（公开）：

```text
ghcr.io/<owner>/openeuler-nginx-build-env:20.03-lts-glibc2.28-arm64
ghcr.io/<owner>/openeuler-nginx-build-env:20.03-lts-glibc2.28-x86_64
ghcr.io/<owner>/openeuler-nginx-build-env:22.03-lts-glibc2.34-arm64
ghcr.io/<owner>/openeuler-nginx-build-env:22.03-lts-glibc2.34-x86_64
ghcr.io/<owner>/openeuler-nginx-build-env:24.03-lts-glibc2.38-arm64
ghcr.io/<owner>/openeuler-nginx-build-env:24.03-lts-glibc2.38-x86_64
```

- tag 组成为 `<openEuler LTS 版本线>-glibc<glibc 基线>-<架构>`；每个 tag 对应单一平台，不设 `latest`。
- tag 使用 LTS 版本线（如 `24.03-lts`），`FROM` 使用对应的 SP4 基础镜像（如 `openeuler/openeuler:20.03-lts-sp4` / `22.03-lts-sp4` / `24.03-lts-sp4`）。`image.yml` 解析基础镜像 digest 并记录到镜像 label。
- 镜像包含编译工具链（gcc、binutils、perl 以及 pcre2/zlib/glibc/libxcrypt 的 devel 包、git、gnupg2 等）。OpenSSL 在 nginx 构建阶段从源码编译并嵌入二进制。
- 镜像构建时检查 `pcre2 / zlib / libcrypt / glibc` 的 `.a` 静态归档是否存在；在 openEuler 中这些文件由 `*-devel` 包提供。

`image.yml` 在 push 到 `main` 且改动 `docker/Dockerfile.toolchain`、`config/bases.tsv`、`scripts/matrix.py` 或 `.github/workflows/image.yml` 时自动运行；也可通过 `workflow_dispatch` 手动触发，并按 `glibc_base` 与 `arch` 筛选。`glibc_base` 为下拉选择：`all`（当前全部 `ready` 行，包含 `2.28`）、`2.28`、`2.34`、`2.38`；`arch` 为下拉选择：`all`、`arm64`、`x86_64`。`config/bases.tsv` 记录当前可构建的 openEuler 版本与 glibc 基线。

### 测试环境镜像（openeuler-nginx-test-env）

`openeuler-nginx-test-env` 提供运行 nginx-tests 测试套件的环境，tag 与构建环境镜像一致：

```text
ghcr.io/<owner>/openeuler-nginx-test-env:20.03-lts-glibc2.28-arm64
ghcr.io/<owner>/openeuler-nginx-test-env:20.03-lts-glibc2.28-x86_64
ghcr.io/<owner>/openeuler-nginx-test-env:22.03-lts-glibc2.34-arm64
ghcr.io/<owner>/openeuler-nginx-test-env:22.03-lts-glibc2.34-x86_64
ghcr.io/<owner>/openeuler-nginx-test-env:24.03-lts-glibc2.38-arm64
ghcr.io/<owner>/openeuler-nginx-test-env:24.03-lts-glibc2.38-x86_64
```

- 镜像包含 Perl 测试栈（`prove`、`Test::More`、`TAP::Harness`、`IO::Socket::SSL`、`Net::SSLeay`、`JSON::PP`、`IO::Compress` 等）与 `nginx/nginx-tests` 源码；镜像内克隆的源码提交记录在 `/opt/nginx-tests/COMMIT`。
- 镜像构建时校验上述核心模块可用；`perl-FCGI` 来自 everything 仓库，采用尽力安装，缺失时镜像仍可构建，对应的 fastcgi 测试会跳过。
- 由 `testenv.yml` 构建：push 到 `main` 且改动 `docker/Dockerfile.testenv`、`config/bases.tsv`、`scripts/matrix.py` 或 `.github/workflows/testenv.yml` 时自动运行；也可通过 `workflow_dispatch` 手动触发，并按 `glibc_base` 与 `arch` 筛选。`glibc_base` 为下拉选择：`all`（当前全部 `ready` 行，包含 `2.28`）、`2.28`、`2.34`、`2.38`；`arch` 为下拉选择：`all`、`arm64`、`x86_64`。

## 构建

### 构建 nginx（build.yml）

`build.yml` 支持 `workflow_call` 与 `workflow_dispatch`；`rc.yml`、`release.yml` 通过 `workflow_call` 调用，也可在 Actions 页面手动运行 **Build nginx**。

- 按 `config/bases.tsv` 的 `ready` 行与 `glibc_base` / `arch` 筛选结果展开 glibc 基线 × 架构矩阵；每个组合在对应工具链镜像中构建，实际使用的工具链镜像 digest 记录到 `BUILD_INFO.txt`。
- `arm64` 使用 `ubuntu-24.04-arm`，`x86_64` 使用 `ubuntu-24.04`。
- 产物与校验和作为 Actions artifact 上传（`archive: false`，artifact 名称即文件名，保留 30 天）。

#### 输入参数

| 输入 | 默认值 | 说明 |
| --- | --- | --- |
| `nginx_version` | `1.30.9` | nginx 版本（对应 nginx.org/download 的 tag） |
| `openssl_version` | `3.5.10` | OpenSSL 版本（对应 OpenSSL GitHub Releases 的 tag） |
| `glibc_base` | `all` | 下拉选择：`all`（`config/bases.tsv` 中全部 `ready` 行，包含 `2.28`）、`2.28`、`2.34`、`2.38` |
| `profile` | `standard` | 下拉选择：`minimal`、`standard`、`full` |
| `arch` | `all` | 下拉选择：`all`（两种架构）、`arm64`、`x86_64` |
| `strip` | `true` | 是否 strip 二进制；取消勾选可保留符号信息 |

#### 模块档位（profile）

`profile` 控制传给 nginx `./configure` 的模块选项（未列出的模块按 nginx 默认启用）：

| profile | 额外启用的模块 |
| --- | --- |
| `minimal` | `http_ssl` |
| `standard` | ssl、http2、realip、stub_status、gzip_static、stream（+ssl、realip）、threads |
| `full` | standard + http3、secure_link、sub、auth_request、dav、slice、stream ssl_preread |

### 持续集成（ci.yml）

`ci.yml` 在 `pull_request` 以及 push 到 `main` 且改动 `scripts/**`、`conf/**`、`config/**`、`docker/**` 或 `.github/workflows/**` 时运行：

- **smoke**：在 openEuler 24.03 LTS SP4、glibc 2.38、arm64 的工具链镜像中，以 `full` profile 构建 nginx 1.30.9 + OpenSSL 3.5.10 的冒烟产物，并执行运行时冒烟测试；产物上传为 `smoke-nginx-arm64`。
- **nginx-tests**：调用 `test.yml`，以 `report_only: true` 对上述产物（glibc 2.38、arm64）运行 nginx-tests，测试失败不阻断 CI。

### 自行构建步骤（Fork 后运行 Actions）

1. Fork 本仓库；
2. 手动运行 **Build toolchain images**（`image.yml`），构建自己名下的工具链镜像；
3. 如需运行 RC 或 Release，手动运行 **Build test images**（`testenv.yml`）构建测试环境镜像；
4. 手动运行 **Build nginx**（`build.yml`），填写版本、glibc 基线、架构、模块档位等参数；
5. 在 Actions 的 artifacts 中获取产物，或运行 **Release** 工作流发布。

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

## 验证

### 源码与二进制检查

构建流程执行以下检查：

1. **源码校验**：使用 nginx.org 公布的维护者 PGP 公钥验证 nginx 源码包；使用官方 sha256 文件校验 OpenSSL 源码包。
2. **二进制静态检查**（[verify.sh](scripts/verify.sh)）：
   - 架构与 `file` 输出一致；
   - 存在 `PT_INTERP`（动态链接的 glibc 可执行文件）；
   - 二进制引用的最高 `GLIBC_x.y` 版本不高于基座 glibc；
   - `NEEDED` 仅允许 glibc 系列库；`libssl`、`libcrypto`、`libpcre2`、`libz`、`libcrypt` 不得作为动态依赖；
   - `nginx -V` 报告的 OpenSSL 版本与输入一致。
3. **运行时冒烟测试**（[verify.sh](scripts/verify.sh)）：在临时目录解压后执行 `nginx -t`，启动进程，`curl` 检查响应，随后停止并检查进程退出。
4. **构建信息与许可**：`BUILD_INFO.txt` 记录 nginx/OpenSSL 版本、glibc 基线、工具链镜像 digest、gcc/binutils/glibc 版本及 `nginx -V` 输出；包内包含本仓库 MIT 许可证、nginx 的 `LICENSE` 和 OpenSSL 的 `LICENSE.txt`。

### nginx-tests

- **测试范围**：`test.yml` 是可复用测试工作流（`workflow_call`），按 `config/bases.tsv` 展开全部 `ready` 的 glibc 基线 × 架构组合；每个组合下载对应的构建产物，在对应的 `openeuler-nginx-test-env` 镜像（digest 由 `test.yml` 解析并记录）中运行 `nginx/nginx-tests`。
- **测试代码**：运行前从 `nginx/nginx-tests` 的 `master` 拉取最新代码（拉取失败时使用镜像内副本）；实际 commit 写入报告。
- **执行方式**：以普通用户 `nobody` 运行；每个 `.t` 文件单独执行（`perl -Ilib`），单文件超时 300 秒，最多同时运行两个测试文件。
- **门禁**：出现失败文件或失败断言，或通过文件数低于 300（默认 `min_passed_files`）时，测试失败。`rc.yml` 与 `release.yml` 的发布作业依赖该测试，任一组合失败则不发布；`ci.yml` 以 `report_only: true` 调用，不阻断 CI。
- **结果**：每个测试作业在 Job Summary 记录测试镜像及其 digest、nginx-tests commit、文件与断言的通过/失败/跳过数及失败文件列表；TAP 日志上传为 `nginx-tests-tap-glibc<glibc基线>-<架构>` artifact（保留 14 天）。跳过项为测试套件按可用模块或依赖缺失产生的 skip，不计为失败。

### 测试报告与发布资产

`rc.yml` 与 `release.yml` 的 `publish` 作业使用 [test_report.py](scripts/test_report.py) 读取各组合的 TAP 日志与 `metadata.env`，校验全部 `ready` 组合齐全且无失败，然后生成 Release/RC 说明正文与各组合报告：

- Release/RC 说明正文包含版本与构建信息、下载与校验命令、测试使用方式（测试套件及 commit、测试环境镜像、被测对象、执行方式）、各组合的文件与断言统计、Actions 运行链接；
- 每个组合生成一个 `REPORT.md`，与全部 `.tap`、`status.tsv`、`metadata.env` 一起打包为 `tests-report-nginx-<nginx版本>-openssl<OpenSSL版本>-glibc<glibc基线>-linux-<架构>.tar.gz`；压缩包顶层目录与压缩包同名（去掉 `.tar.gz`），不含 `./` 条目；
- 每个测试报告包生成同名 `.tar.gz.sha256` 校验文件；发布资产包含全部 `ready` 组合（当前 6 个）的二进制包及其 `.sha256`，以及对应的测试报告包及其 `.sha256`。

## 上游版本检测与 RC 构建

`rc.yml` 每天北京时间 01:24（UTC 17:24）检查上游版本，检测到新组合时构建、运行 nginx-tests 并发布预发布版本（prerelease）。

| 来源 | 取用规则 |
| --- | --- |
| nginx | <https://nginx.org/en/download.html> 中标注 `Stable version` 的版本 |
| OpenSSL | <https://openssl-library.org/source/> 发布表中标注 `[LTS]` 的行 |

两个页面解析失败时工作流直接失败，不会以空版本继续构建。

| 输入 | 默认值 | 说明 |
| --- | --- | --- |
| `force` | `false` | 即使 RC 已存在也重新构建并发布 |
| `nginx_version` | 空 | 覆盖检测到的 nginx Stable 版本 |
| `openssl_version` | 空 | 覆盖检测到的 OpenSSL LTS 版本 |

RC 固定使用 `glibc_base=all`、`arch=all`、`profile=standard`、`strip=true`。发布前在全部 `ready` 组合（当前 6 个）上运行 nginx-tests；任一组合失败则不发布，构建产物保留在本次 Actions 运行的 artifacts 中。

RC 的 tag 为 `nginx-<nginx版本>-openssl-<openssl版本>-rc`，以 prerelease 形式发布，说明正文带预发布提示，资产按上述格式附带全部 `ready` 组合（当前 6 个）的二进制包与测试报告包及各自的 `.sha256`。已存在同名 tag 时默认跳过构建；手动触发时用 `force` 可强制重建，指定 `nginx_version` 或 `openssl_version` 也会按指定版本重建并覆盖发布。

## 发布正式版本

正式版本不随检测自动发布，需在 Actions 页面手动运行 **Release**（`release.yml`）。

| 输入 | 默认值 | 说明 |
| --- | --- | --- |
| `nginx_version` | `1.30.9` | 必填，nginx 版本 |
| `openssl_version` | `3.5.10` | 必填，OpenSSL 版本 |
| `profile` | `standard` | 模块档位，下拉选择：`minimal`、`standard`、`full` |

工作流执行：

1. `build`：以 `glibc_base=all`、`arch=all`、`strip=true` 调用 `build.yml` 构建全部组合；
2. `test`：调用 `test.yml` 运行全部组合的 nginx-tests，失败则不发布；
3. `publish`：校验二进制包 `.sha256`，生成说明正文与各组合的 `REPORT.md`，打包 `tests-report-nginx-...tar.gz` 及其 `.sha256`；对 `dist/*.tar.gz`（全部 `ready` 组合的二进制包，当前 6 个）生成 SLSA provenance attestation；发布 tag `nginx-<nginx版本>-openssl-<openssl版本>`，标题为 `nginx <版本> + OpenSSL <版本> (portable, openEuler)`。

Release/RC 页面正文由 `test_report.py` 生成，包含版本与构建信息、下载与校验命令、测试使用方式、全部 `ready` 组合（当前 6 个）的测试明细表与 Actions 运行链接。已存在同名 Release 时覆盖上传资产并更新正文。

OpenSSL 静态链接在二进制中，其版本随新的构建产物更新，与系统 `openssl-libs` 的版本相互独立。

## 非官方声明

本项目是非官方构建，与 F5, Inc. 及任何 Linux 发行版厂商无关联，也未获得其背书或支持。nginx 是 F5, Inc. 的商标。

## 许可证

本仓库脚本采用 MIT 许可证；nginx 为 BSD-2-Clause，OpenSSL 为 Apache-2.0。
