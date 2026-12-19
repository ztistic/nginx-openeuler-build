# nginx-openeuler-build

本项目通过 GitHub Actions 在 openEuler 容器中构建 nginx 二进制包，并以 nginx-tests 测试套件验证后发布。当本地没有对应的构建环境（如 ARM64 机器或完整编译工具链）时，编译在 GitHub 托管的 runner 上完成。产物为非官方、可重定位的 nginx 包，支持 Linux `arm64` 与 `x86_64`，普通用户权限即可运行。

## 工作方式

1. **工具链镜像**：`image.yml` 以 openEuler 官方镜像为基础安装编译依赖，构建 `openeuler-nginx-build-env` 并推送到 GHCR；
2. **nginx 构建**：`build.yml` 按 glibc 基线 × 架构展开矩阵，`arm64` 使用 `ubuntu-24.04-arm`、`x86_64` 使用 `ubuntu-24.04` 的 runner，在对应的工具链镜像中编译、验证并打包；
3. **测试与发布**：`test.yml` 在 `openeuler-nginx-test-env` 镜像中对每个产物运行 nginx-tests；`release.yml` 每日检测上游版本并自动构建、测试、发布正式版本，`rc.yml` 手动发布预发布版本。任一组合的测试失败时不发布。

产物解压后由普通用户权限运行，全部运行时路径基于 `-p` 前缀。

## 产物特点

| 项目 | 说明 |
| --- | --- |
| 链接方式 | glibc 动态链接，其余依赖静态链接 |
| OpenSSL | 构建阶段从源码编译并静态嵌入二进制 |
| pcre2 / zlib / libcrypt | 静态链接（静态归档由 openEuler 的 `*-devel` 包提供） |
| 包形态 | 一个 tar.gz 压缩包，附同名 `.tar.gz.sha256` 校验文件 |
| 权限要求 | 无需 root |
| 默认配置 | 监听 8080 端口（含注释状态的 8443 TLS 示例） |

glibc 采用动态链接，产物依赖目标系统的 glibc 版本，存在对应的 **glibc 符号版本下限**；OpenSSL、pcre2、zlib、libcrypt 静态链接进二进制，不依赖目标系统安装的对应软件包。

## glibc 基线与架构

每次发布按 **glibc 基线 × 架构** 各提供一份包：glibc 基线 2.28 / 2.34 / 2.38，架构 arm64 / x86_64，共 6 个组合。选择时参考目标系统的最低 glibc 版本：

| glibc 基线 | 构建基座 |
| --- | --- |
| **2.28** | openEuler 20.03 LTS SP4 |
| **2.34** | openEuler 22.03 LTS SP4 |
| **2.38** | openEuler 24.03 LTS SP4 |

产物的动态依赖仅包含 glibc 系列库，适用于 glibc 版本不低于所选基线的 Linux 环境；使用 musl 的发行版（如 Alpine）不适用。构建与测试基于上表的 openEuler 基座进行。

## 包名与校验

包名按 nginx 版本 → OpenSSL 版本 → glibc 基线 → 平台 → 架构 的顺序组成：

```text
nginx-1.30.9-openssl3.5.10-glibc2.34-linux-arm64.tar.gz
```

每个二进制包附带一个同名 `.tar.gz.sha256` 校验文件，内容为 `sha256sum` 原生输出的一行 `<hash>  <文件名>`。例如：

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

构建环境镜像发布在 GHCR（公开）：

```text
ghcr.io/<owner>/openeuler-nginx-build-env:20.03-lts-glibc2.28-arm64
ghcr.io/<owner>/openeuler-nginx-build-env:20.03-lts-glibc2.28-x86_64
ghcr.io/<owner>/openeuler-nginx-build-env:22.03-lts-glibc2.34-arm64
ghcr.io/<owner>/openeuler-nginx-build-env:22.03-lts-glibc2.34-x86_64
ghcr.io/<owner>/openeuler-nginx-build-env:24.03-lts-glibc2.38-arm64
ghcr.io/<owner>/openeuler-nginx-build-env:24.03-lts-glibc2.38-x86_64
```

- tag 组成为 `<openEuler LTS 版本线>-glibc<glibc 基线>-<架构>`；每个 tag 对应单一平台。
- tag 使用 LTS 版本线（如 `24.03-lts`），`FROM` 使用对应的 SP4 基础镜像（`openeuler/openeuler:20.03-lts-sp4` / `22.03-lts-sp4` / `24.03-lts-sp4`）。`image.yml` 在构建前解析基础镜像 digest，并记录到镜像 label。
- 镜像包含编译工具链：gcc、make、binutils、perl、git、gnupg2，以及 pcre2 / zlib / glibc / libxcrypt 的 `-devel` 包。OpenSSL 不在镜像中，由 nginx 构建阶段从源码编译并嵌入二进制。
- 镜像构建时检查 `pcre2 / zlib / libcrypt / glibc` 的 `.a` 静态归档存在；在 openEuler 中这些文件由 `*-devel` 包提供，静态归档缺失时镜像构建直接失败。

`image.yml` 在 push 到 `main` 且改动 `docker/Dockerfile.toolchain`、`config/bases.tsv`、`scripts/matrix.py` 或 `.github/workflows/image.yml` 时自动运行；也可通过 `workflow_dispatch` 手动触发，并按 `glibc_base` 与 `arch` 筛选。`glibc_base` 下拉选择：`all`（全部 `ready` 行，并预构建 `planned` 行）、`2.28`、`2.34`、`2.38`；`arch` 下拉选择：`all`、`arm64`、`x86_64`。`config/bases.tsv` 是 openEuler 版本与 glibc 基线映射的唯一事实来源。

### 测试环境镜像（openeuler-nginx-test-env）

`openeuler-nginx-test-env` 提供运行 nginx-tests 测试套件的环境，tag 与工具链镜像一致：

```text
ghcr.io/<owner>/openeuler-nginx-test-env:20.03-lts-glibc2.28-arm64
ghcr.io/<owner>/openeuler-nginx-test-env:20.03-lts-glibc2.28-x86_64
ghcr.io/<owner>/openeuler-nginx-test-env:22.03-lts-glibc2.34-arm64
ghcr.io/<owner>/openeuler-nginx-test-env:22.03-lts-glibc2.34-x86_64
ghcr.io/<owner>/openeuler-nginx-test-env:24.03-lts-glibc2.38-arm64
ghcr.io/<owner>/openeuler-nginx-test-env:24.03-lts-glibc2.38-x86_64
```

- 镜像包含 Perl 测试栈（`prove`、`Test::More`、`TAP::Harness`、`IO::Socket::SSL`、`Net::SSLeay`、`JSON::PP`、`IO::Compress` 等）与 `nginx/nginx-tests` 源码；源码保留 `.git` 以便测试前刷新，镜像内克隆的提交记录在 `/opt/nginx-tests/COMMIT`。
- 镜像构建时校验上述核心模块可用；`perl-FCGI` 来自 everything 仓库，采用尽力安装：缺失时镜像仍可构建，对应的 fastcgi 测试跳过。
- 由 `testenv.yml` 构建：push 到 `main` 且改动 `docker/Dockerfile.testenv`、`config/bases.tsv`、`scripts/matrix.py` 或 `.github/workflows/testenv.yml` 时自动运行；也可通过 `workflow_dispatch` 手动触发，并按 `glibc_base` 与 `arch` 筛选，选项与 `image.yml` 一致。

## 构建

### 构建 nginx（build.yml）

`build.yml` 支持 `workflow_call` 与 `workflow_dispatch`；`rc.yml`、`release.yml` 通过 `workflow_call` 调用，也可在 Actions 页面手动运行 **Build nginx**。

- 按 `config/bases.tsv` 的 `ready` 行与 `glibc_base` / `arch` 筛选结果展开 glibc 基线 × 架构矩阵；`planned` 行不在 `all` 中，仅可按 glibc 值显式选择。
- 规划阶段将工具链镜像固定为 digest；每个组合在对应工具链镜像中构建，实际使用的镜像 digest 记录到 `BUILD_INFO.txt`。
- `arm64` 使用 `ubuntu-24.04-arm`，`x86_64` 使用 `ubuntu-24.04`。
- 打包后先执行运行时冒烟测试，再将产物与校验和作为 Actions artifact 上传（`archive: false`，artifact 名称即文件名，保留 30 天）。

#### 输入参数

| 输入 | 默认值 | 说明 |
| --- | --- | --- |
| `nginx_version` | `1.30.9` | nginx 版本（对应 nginx.org/download 的版本号） |
| `openssl_version` | `3.5.10` | OpenSSL 版本（对应 OpenSSL GitHub Releases 的 tag） |
| `glibc_base` | `all` | 下拉选择：`all`（`config/bases.tsv` 中全部 `ready` 行）、`2.28`、`2.34`、`2.38` |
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

## 验证

### 源码与二进制检查

构建流程执行以下检查：

1. **源码校验**：使用 nginx.org 公布的维护者 PGP 公钥（`nginx.org/en/pgp_keys.html` 列出的公钥文件及 `nginx_signing.key`）验证 nginx 源码包签名；使用官方发布的 sha256 文件校验 OpenSSL 源码包。
2. **二进制静态检查**（[verify.sh](scripts/verify.sh) 的 `binary` 模式）：
   - `file` 输出的架构与目标架构一致；
   - 存在 `PT_INTERP`（动态链接的 glibc 可执行文件）；
   - 二进制引用的最高 `GLIBC_x.y` 符号版本不高于基座 glibc；
   - `NEEDED` 仅包含 glibc 系列库（`libc`、`libm`、`libdl`、`libpthread`、`librt`、`libresolv`、`ld-linux`）；`libssl`、`libcrypto`、`libpcre2`、`libz`、`libcrypt` 不作为动态依赖出现；
   - `nginx -V` 报告的 OpenSSL 版本与输入一致。
3. **运行时冒烟测试**（[verify.sh](scripts/verify.sh) 的 `runtime` 模式）：复制默认配置并替换为环回地址上的临时端口，依次执行 `nginx -t`、启动进程、`curl` 检查首页响应、发送退出信号，并确认进程结束（兼容容器内 PID 1 不回收子进程产生的僵尸状态）。
4. **构建信息与许可**：`BUILD_INFO.txt` 记录 nginx/OpenSSL 版本、glibc 基线、工具链镜像 digest、gcc/binutils/glibc 版本及 `nginx -V` 输出；包内包含本仓库 MIT 许可证、nginx 的 `LICENSE` 和 OpenSSL 的 `LICENSE.txt`。

### nginx-tests

- **测试范围**：`test.yml` 是可复用测试工作流（`workflow_call`），按 `config/bases.tsv` 展开全部 `ready` 的 glibc 基线 × 架构组合；每个组合下载对应的构建产物，在对应的 `openeuler-nginx-test-env` 镜像中运行 `nginx/nginx-tests`。测试镜像在规划阶段固定为 digest 并写入报告。
- **测试代码**：运行前从 `nginx/nginx-tests` 的 `master` 拉取最新代码；拉取失败时使用镜像内置副本。实际使用的 commit 写入 Job Summary 与发布报告。
- **执行方式**：以普通用户 `nobody` 运行；每个 `.t` 文件单独执行（`perl -Ilib`），单文件超时 300 秒，最多同时运行 2 个测试文件。
- **门禁**：出现失败文件或失败断言，或通过文件数低于 300（`min_passed_files` 默认值）时，测试失败。`rc.yml` 与 `release.yml` 的发布作业依赖该测试，任一组合失败则不发布；`ci.yml` 以 `report_only: true` 调用，不阻断 CI。
- **结果**：每个测试作业在 Job Summary 记录测试镜像及其 digest、nginx-tests commit、文件与断言的通过/失败/跳过数及失败文件列表；TAP 日志上传为 `nginx-tests-tap-glibc<glibc基线>-<架构>` artifact（保留 14 天）。跳过项为测试套件按可用模块或依赖缺失产生的 skip，不计为失败。

### 测试报告与发布资产

`rc.yml` 与 `release.yml` 的 `publish` 作业使用 [test_report.py](scripts/test_report.py) 读取各组合的 TAP 日志与 `metadata.env`，校验全部 `ready` 组合齐全且无失败文件、无失败断言，然后生成 Release/RC 说明正文与各组合报告：

- 说明正文包含版本与构建信息、下载与校验命令、测试方式（测试套件及 commit、测试环境镜像、被测对象、执行方式）、各组合的文件与断言统计、Actions 运行链接；
- 每个组合生成一个 `REPORT.md`，与该组合的全部 `.tap`、`status.tsv`、`metadata.env` 一起打包为 `tests-report-nginx-<nginx版本>-openssl<OpenSSL版本>-glibc<glibc基线>-linux-<架构>.tar.gz`；压缩包顶层目录与压缩包同名（去掉 `.tar.gz`）；
- 每个测试报告包生成同名 `.tar.gz.sha256` 校验文件；发布资产包含全部 `ready` 组合（当前 6 个）的二进制包及其 `.sha256`，以及对应的测试报告包及其 `.sha256`。

## 上游版本检测与正式版发布

`release.yml` 每日 UTC 17:24（北京时间 01:24）检测上游版本；检测到尚未发布过正式版的版本组合时，自动构建、运行 nginx-tests 并发布正式 Release。也可在 Actions 页面手动运行 **Release**。

| 来源 | 取用规则 |
| --- | --- |
| nginx | <https://nginx.org/en/download.html> 中标注 `Stable version` 的版本 |
| OpenSSL | <https://openssl-library.org/source/> 发布表中标注 `[LTS]` 的行 |

两个页面的解析失败时工作流直接失败，不以空版本继续构建。

| 输入 | 默认值 | 说明 |
| --- | --- | --- |
| `nginx_version` | 空 | 覆盖检测到的 nginx Stable 版本 |
| `openssl_version` | 空 | 覆盖检测到的 OpenSSL LTS 版本 |
| `profile` | `standard` | 模块档位，下拉选择：`minimal`、`standard`、`full` |

定时触发使用检测到的版本与 `standard` profile，已存在同名 tag 时跳过；手动触发时无论同名 Release 是否已存在都会重建并覆盖发布（版本留空则使用检测值）。

工作流按顺序执行：

1. `check`：检测上游版本，判断是否需要构建；
2. `build`：以 `glibc_base=all`、`arch=all`、`strip=true` 调用 `build.yml` 构建全部组合；
3. `test`：调用 `test.yml` 运行全部组合的 nginx-tests，任一组合失败则不发布；
4. `publish`：校验二进制包 `.sha256`，生成说明正文与各组合的 `REPORT.md`，打包测试报告包及其 `.sha256`；对 `dist/*.tar.gz`（全部 `ready` 组合的二进制包，当前 6 个）生成 SLSA provenance attestation；发布 tag `nginx-<nginx版本>-openssl-<openssl版本>`，标题为 `nginx <版本> + OpenSSL <版本>`。

Release 页面正文由 `test_report.py` 生成，包含版本与构建信息、下载与校验命令、测试方式、全部 `ready` 组合的测试明细表与 Actions 运行链接。已存在同名 Release 时覆盖上传资产并更新正文，同时清理旧版遗留的 `SHA256SUMS` 与合并 TAP 包。

OpenSSL 静态链接在二进制中，其版本随构建产物更新，与目标系统安装的 `openssl-libs` 版本相互独立。

## 预发布版本（RC）

`rc.yml` 在 Actions 页面手动运行 **RC build**，用于以预发布（prerelease）形式提前发布检测到的或指定的版本组合。

| 输入 | 默认值 | 说明 |
| --- | --- | --- |
| `force` | `false` | 即使 RC 已存在也重新构建并发布 |
| `nginx_version` | 空 | 覆盖检测到的 nginx Stable 版本 |
| `openssl_version` | 空 | 覆盖检测到的 OpenSSL LTS 版本 |

RC 固定使用 `glibc_base=all`、`arch=all`、`profile=standard`、`strip=true`。发布前在全部 `ready` 组合（当前 6 个）上运行 nginx-tests；任一组合失败则不发布，构建产物保留在本次 Actions 运行的 artifacts 中。

RC 的 tag 为 `nginx-<nginx版本>-openssl-<openssl版本>-rc`，以 prerelease 形式发布，说明正文由 `test_report.py` 生成并带预发布提示，资产包含全部 `ready` 组合的二进制包与测试报告包及各自的 `.sha256`。已存在同名 tag 时默认跳过构建；使用 `force` 或指定 `nginx_version` / `openssl_version` 会重新构建并覆盖发布。

## 非官方声明

本项目是非官方构建，与 F5, Inc. 及任何 Linux 发行版厂商无关联，也未获得其背书或支持。nginx 是 F5, Inc. 的商标。

## 许可证

本仓库脚本采用 MIT 许可证；nginx 为 BSD-2-Clause，OpenSSL 为 Apache-2.0。
