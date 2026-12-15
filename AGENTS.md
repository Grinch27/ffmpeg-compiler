# AGENTS.md — FFmpeg Compiler

<!--
Repository: Grinch27/ffmpeg-compiler
Part I: canonical v1.2.0 from Grinch27/github-actions/docs/agents/part-i.md.
Part II: repository-specific rules; not part of canonical synchronization.
Part II includes the independent, nonpublishing FFmpeg image test workflow.
-->

# Part I — GitHub Actions 通用规范（统一维护）

<!-- BEGIN: NEW WORKFLOW RULES -->
<!-- COMMON_RULES_VERSION: 1.3.0 -->
<!-- COMMON_RULES_SOURCE: Grinch27/github-actions/docs/agents/part-i.md -->

## 1. 适用范围与基本原则

本部分用于规范本项目及未来可复用的 GitHub Actions 工作流设计。

### 1.1 基本原则

- GitHub Actions 工作流分为 Non-container 和 Container 两种路线。
- 所有新项目原则上先实现 Non-container 基础路线。
- 基础路线稳定后，才开展以追新为目的的 Container 路线。
- 所有远程 Action 的 `uses` 引用必须采用经过探测的 `main` 或 `master` 分支。
- 所有适用工作流必须使用统一的 `runner-image` Job。
- 其他普通 Ubuntu Runner Job 必须使用 `needs.runner-image.outputs.RUNNER_IMAGE`。
- 工作流语法必须符合 GitHub 官方文档。
- 优先使用 `Grinch27/github-actions` 中已有的共享 Actions。
- 不因追求简化、统一或追新而破坏已经验证的构建功能。
- 不擅自修改已有的权限、私有数据处理、构建或发布边界。

### 1.2 规范层级

本文件分为两部分：

- Part I：通用 GitHub Actions 工作流规范。
- Part II：各仓库独立维护的项目专属约束（不参与同步）。

两部分相互独立，但在实际执行时共同生效。

通用工作流规范不能覆盖项目专属的安全、隐私、设备操作和授权限制。

如果两部分存在实质冲突，应先报告并确认，不得自行忽略其中一部分。

---

## 2. GitHub Actions 双路线规范

### 2.1 Non-container — 基础路线

参考文件：

[Grinch27/openwrt-compiler/build-openwrt.yml](https://github.com/Grinch27/openwrt-compiler/blob/main/.github/workflows/build-openwrt.yml)（跨仓库基础路线参考）

所有新项目原则上先使用 Non-container 构建路线。

主要特征：

- 直接使用 GitHub-hosted Ubuntu Runner。
- 在 Runner 上安装所需软件包与工具链。
- 在 Runner 上完成源码获取、构建和验证。
- 使用共享 Actions 管理通用环境。
- 使用动态 Runner Image 解析机制。
- 保留必要的构建阶段、错误状态和验证证据。

Non-container 是项目最初的开发和调试路线。

只有经过实际构建验证，才能将其视为稳定基础。

不得仅凭 YAML 语法检查、单元测试或部分 Job 成功，就认定完整构建路线已经稳定。

### 2.2 Container — 进阶路线

参考文件：

[Grinch27/uboot-mtk-compiler/uboot_allinone.yml](https://github.com/Grinch27/uboot-mtk-compiler/blob/main/.github/workflows/uboot_allinone.yml)（跨仓库 Container 路线参考）

重点参考该文件的前 200 行。

重点学习：

1. Workflow 顶层配置。
2. `run-name`。
3. `permissions`。
4. `defaults`。
5. 顶层 `env`。
6. `runner-image` Job。
7. `toolchain` Job。
8. `needs` 与 `outputs`。
9. `container`。
10. YAML Anchors 与 Aliases。
11. Job 环境变量与共享 Action 的组织方式。

Container 路线的主要目的是：

- 使用更新的 Ubuntu 容器环境。
- 探索更新的 GCC、Clang、JDK 等工具链。
- 隔离宿主 Runner 与构建环境。
- 减少宿主 Runner 预装软件带来的影响。
- 在保证构建正确性的基础上研究维护优化。

优先参考 GitHub Actions 原生 Job Container：

```yaml
jobs:
  build:
    needs: runner-image
    runs-on: ${{ needs.runner-image.outputs.RUNNER_IMAGE }}
    container:
      image: ubuntu:devel
```

`ubuntu:devel` 只是追新路线的参考示例，不是所有项目必须采用的镜像。

容器发行版和工具链版本必须结合实际项目兼容性决定。

使用 `docker run` 手动运行构建容器时，需要与 Job 级 `container:` 区分。

不得无条件复制参考项目中的 `--privileged`、Docker Socket 挂载、宿主设备挂载或安全隔离关闭参数。

### 2.3 路线开发顺序

标准开发顺序：

```text
Non-container
    |
    v
完成基础构建
    |
    v
实际验证
    |
    v
形成稳定基线
    |
    v
Container
    |
    v
探索新环境与新工具链
    |
    v
构建与兼容性验证
```

Container 路线出现失败时，必须区分：

- 源码自身问题。
- 构建脚本问题。
- Runner 环境变化。
- 容器环境变化。
- 工具链版本变化。
- 工作流配置问题。

已经采用 Container 的现有项目不因本规范而自动重构。

是否补建 Non-container 路线、是否迁移为原生 Job Container，必须作为单独任务研究和批准。

---

## 3. GitHub Actions uses 引用规范

### 3.1 强制使用 main/master

所有远程 GitHub Action 的 `steps[*].uses` 必须使用 `main` 或 `master` 分支。

禁止：

- 固定 Commit SHA。
- 固定版本 Tag。
- `@v1`、`@v2`、`@v3`、`@v4`、`@v5` 等版本引用。
- 未经探测的分支引用。

正确示例：

```yaml
- name: Checkout
  uses: actions/checkout@main

- name: Upload Artifact
  uses: actions/upload-artifact@main

- name: Resolve runner-image
  uses: Grinch27/github-actions/.github/actions/resolve-runner-image@main
```

### 3.2 一次性分支探测

每次引入一个新的远程 Action 时：

1. 检查仓库是否存在。
2. 检查其默认分支。
3. 探测 `main` 和 `master` 是否存在。
4. 检查实际 Action 入口文件。
5. 检查 Action 输入、输出和运行条件。
6. 选择有效的默认分支引用。

选择规则：

- 默认分支为 `main`：使用 `@main`。
- 默认分支为 `master`：使用 `@master`。
- 两者都存在：以仓库默认分支为准。
- 均不可用：停止自动生成并报告。
- 探测失败：不得猜测。

分支探测在编写时执行一次。

正常工作流运行时，不必重复查询默认分支。

### 3.3 引用边界

本规则适用于远程 GitHub Action 的 `steps[*].uses`。

以下形式分别处理：

- 本地 Action：`uses: ./...`，不需要远程分支引用。
- Reusable Workflow：`jobs.<job_id>.uses`，需要额外核对调用语法和运行限制。
- `docker://` Action：不具备 `@main/@master` 形式，暂不自动套用分支规则。

遇到不能直接使用 `main/master` 的依赖，不得静默改用固定版本。

必须报告实际限制和可行替代方案。

### 3.4 动态依赖风险

`main/master` 是动态引用，会随上游分支更新。

因此：

- 必须核对 Action 来源。
- 不得未经批准扩大 Token 或 Secrets 权限。
- 上游接口或行为变化后，应重新执行相关验证。
- 不得将动态引用理解为依赖内容不可变。
- 如果动态依赖带来不可接受的安全或兼容性风险，应报告冲突并停止相关变更。

本规则是用户明确选择的追新策略。

---

## 4. Runner Image 统一解析规范

### 4.1 必须使用共享 Action

所有适用的 GitHub Actions 工作流必须配置：

`Grinch27/github-actions/.github/actions/resolve-runner-image@main`

标准实现：

```yaml
jobs:
  runner-image:
    name: ubuntu-latest - runner-image
    runs-on: ubuntu-latest
    outputs:
      RUNNER_IMAGE: ${{ steps.resolve-runner-image.outputs.RUNNER_IMAGE }}
    steps:
      - name: Resolve runner-image
        id: resolve-runner-image
        uses: Grinch27/github-actions/.github/actions/resolve-runner-image@main
```

### 4.2 其他 Job 必须依赖 runner-image

标准实现：

```yaml
jobs:
  build:
    needs: runner-image
    runs-on: ${{ needs.runner-image.outputs.RUNNER_IMAGE }}
```

存在多个依赖时：

```yaml
jobs:
  build:
    needs:
      - runner-image
      - toolchain
    runs-on: ${{ needs.runner-image.outputs.RUNNER_IMAGE }}
```

要求：

- `runner-image` 必须输出 `RUNNER_IMAGE`。
- 普通 Ubuntu Runner Job 必须包含 `needs: runner-image`。
- 后续 Job 必须从 `needs.runner-image.outputs.RUNNER_IMAGE` 获取 Runner。
- 不允许在后续普通 Job 中重复硬编码 Ubuntu Runner 标签。

### 4.3 引导 Job 例外

`runner-image` Job 自身允许使用：

```yaml
runs-on: ubuntu-latest
```

因为解析 Action 必须先在一个 Runner 上运行。

不得让 `runner-image` Job 依赖自己的输出。

### 4.4 特殊工作流

Reusable Workflow 的调用 Job 不直接支持 `runs-on`。

对于不支持普通 `runs-on` 结构的 Job，需要依据官方语法单独处理。

不得为了满足形式统一而生成无效 YAML。

### 4.5 Runner 与 Container 区分

- `runs-on`：GitHub Actions Job 的宿主 Runner。
- `container.image`：运行该 Job 的容器镜像。

动态 Runner 解析不意味着 Container 镜像必须使用相同版本的 Ubuntu。

---

## 5. GitHub Actions 工作流整体风格

### 5.1 顶层结构

优先采用如下组织顺序：

```yaml
name:

# GitHub Actions workflow syntax reference:
# https://docs.github.com/zh/actions/reference/workflows-and-actions/workflow-syntax
# https://docs.github.com/zh/actions/reference/workflows-and-actions/metadata-syntax#runs-for-composite-actions
# https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations#yaml-anchors-and-aliases

on:

run-name:

permissions:

defaults:

env:

jobs:
```

可以根据实际需要添加：

- `concurrency`。
- Job 输出。
- Container 配置。
- Matrix。
- 其他 GitHub Actions 官方支持的字段。

不为了形式完整而强行添加无用途的配置。

### 5.2 环境变量

优先在顶层 `env` 中存放多个 Job 共用的环境变量。

参考：

```yaml
defaults:
  run:
    shell: bash

env:
  DEBIAN_FRONTEND: noninteractive
  DEBCONF_NONINTERACTIVE_SEEN: "true"
  APT_LISTCHANGES_FRONTEND: none
  NEEDRESTART_MODE: a
  FORCE_UNSAFE_CONFIGURE: "1"
  TZ: Etc/UTC
  LANG: C.UTF-8
  LC_ALL: C.UTF-8
  GIT_TERMINAL_PROMPT: "0"
```

该配置仅为参考集合。

各项目应依据实际需求决定保留哪些变量。

不得将 `FORCE_UNSAFE_CONFIGURE` 等可能影响构建行为的配置作为无条件默认值。

### 5.3 YAML Anchors 与 Aliases

对于多个 Job 重复使用的 Container 配置，优先评估 YAML Anchors。

参考：

```yaml
jobs:
  toolchain:
    needs: runner-image
    runs-on: ${{ needs.runner-image.outputs.RUNNER_IMAGE }}
    container:
      image: &container_image ubuntu:devel

  build:
    needs:
      - runner-image
      - toolchain
    runs-on: ${{ needs.runner-image.outputs.RUNNER_IMAGE }}
    container:
      image: *container_image
```

对于适合复用的 `options`、`volumes` 等，也可以采用同样方式。

YAML Anchors 应用于消除真正重复的配置，不得损害可读性或兼容性。

### 5.4 共享 Actions

优先检查：

`Grinch27/github-actions`

重点复用实际已经存在并经过核验的共享 Actions。

包括但不限于：

- `resolve-runner-image`
- `resolve-toolchain-version`
- `run-sudo`
- `env-toolchain`
- `env-indocker`

不得仅根据名称假定 Action 存在或具有某种功能。

调用之前必须阅读实际的 `action.yml` 或 `action.yaml`，检查输入、输出和运行要求。

### 5.5 权限与安全

`permissions` 根据当前项目既定授权确定。

不得仅因为参考工作流使用 `write-all`，便擅自扩大其他项目的工作流权限。

现有已授权权限不因本次规范制定而自动改变。

### 5.6 Excel 文件处理

使用 pandas 读取与分析 Excel，openpyxl 编辑现有工作簿，XlsxWriter 生成新文件；避免 Blob、原始字节或手工 ZIP/XML 读写，核对公式、格式与数据类型。

### 5.7 Shell / Bash 代码规范

参考 [Google Shell Style Guide](https://google.github.io/styleguide/shellguide.html)，遵循以下规范：

- **函数与变量**：函数使用 `snake_case()`；通过 `local` 声明局部变量并设置默认值。
- **参数传递**：优先使用短、长命名参数（`-x|--long`），通过 `while` + `case` 解析；带值参数使用 `$2` 接收，并通过 `shift 2` 跳过已处理的参数。
- **输入处理**：信任调用方输入，不添加冗余参数校验或错误提示；遇到未知参数直接 `break`，结束参数解析。
- **变量与命令**：变量展开使用双引号，参数透传使用 `"$@"`，命令替换使用 `$(...)`；`local` 声明与命令替换赋值分开，避免掩盖退出状态。
- **格式与兼容性**：新 Bash 代码采用两空格缩进，优先使用 `[[ ]]`；修改现有代码时保持原有风格。区分 Bash 与 POSIX `sh/ash`，避免使用目标 Shell 不支持的语法。
- **验证**：按需执行 Shell 语法检查、ShellCheck 和必要的回归测试。

### 5.8 GPT / Codex / GitHub Actions 执行规范

**适用于 GPT、Codex、GitHub Actions 及其脚本的开发、调试、构建与交付全过程，必须遵守：**

- **禁止冗余核验**：不得主动检查 SHA256、签名证书、DEX、版本标记，不得新增检查步骤或为此下载、扫描产物；现有 SHA256SUMS 无需人工复核。

**核心原则：最小必要验证，禁止无关检查、重复测试及资源浪费。**

---

## 6. 技术文档

GitHub Actions 工作流语法：

https://docs.github.com/zh/actions/reference/workflows-and-actions/workflow-syntax

GitHub Actions Composite Action 元数据语法：

https://docs.github.com/zh/actions/reference/workflows-and-actions/metadata-syntax#runs-for-composite-actions

GitHub Actions YAML Anchors 与 Aliases：

https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations#yaml-anchors-and-aliases

要求：

- 修改工作流时，优先检查官方文档。
- 不推测 GitHub Actions 不支持的语法。
- 不把参考工作流的历史写法当成官方强制规范。
- 对语法、表达式作用域和 Job 依赖进行静态验证。
- 静态检查不能替代真实工作流运行。

---

## 7. 实施与授权边界

本规范仅定义工作流设计与执行边界；是否实际修改或部署由具体任务授权决定。

未经当前任务明确授权，不自动执行：

- 工作流重构。
- Non-container 路线补建。
- Container 路线迁移。
- 依赖升级。
- Action 引用替换。
- Runner 配置修改。
- 源码修改。
- 超出当前任务范围的 Git Commit 或 Push。
- GitHub Actions 工作流触发。

新的规则用于指导后续明确授权的修改任务。

不能因为当前仓库存在与新规范不一致的代码，就自动进行迁移或删除。

<!-- END: NEW WORKFLOW RULES -->

---

# Part II — FFmpeg Compiler 项目专属约束

<!-- BEGIN: PROJECT-SPECIFIC RULES -->

## 分支约束

本项目仅保留 `main`。所有实现、修复、预检和实际运行均在 `main` 完成，不创建临时、测试或开发分支。更新远端 `main` 前检查当前 HEAD 并使用并发更新保护，不强制覆盖其他人的提交。历史分支须先保留需要的代码和提交历史，再按用户授权删除。

## 项目定位

本仓库使用 GitHub Actions 编译 FFmpeg，并提供独立的 OneDrive 视频转 AV1 MP4 流程。修改前应阅读 `README.md`、`docs/onedrive-setup.md`、`.github/workflows/`、`scripts/compress_av1.py`、`scripts/onedrive_batch.py` 和实际调用代码，区分**FFmpeg 源码编译**与**现成容器执行转码**，不得混用两条路线的验收结论。

仅维护四个工作流：`build-ffmpeg.yml`（原生/容器源码编译、CI、定时）、`compress-av1.yml`（OneDrive）和 `compress-av1_ghrelease.yml`（私有 Release 默认全片/可选前 N 帧单组 AV1 编码与详细日志回传）。以及 `(ffmpeg-image)test.yml`（独立 Runner 专用编码镜像和合成视频实验）。现有源码编译和媒体路线保持独立，禁止再次创建只作调用、预检或定时包装的工作流。Release 工作流使用 `READONLY` 下载、`WRITEONLY` 向原 Release 追加唯一命名的成品或报告，不覆盖原附件，不使用公开 Artifact。参考实际 YAML 判断入口、矩阵、构建依赖、上传和发布条件；Part I 的双路线规范不自动授权其他工作流迁移或删减。

## Runner 专用编码环境实验

采用 Native-first、Container-optional：动态 Ubuntu Runner 直接编译和运行是默认路线；手动 `route=container` 保留 F1 的 `ubuntu:devel`、Docker Buildx `--load` 及原生 Docker Run 作为可选对照。同一构建脚本通过 `FFMPEG_PREFIX` 选择安装目录，Docker 封装不作为编码研究的前置条件。仅 main 的相关文件 Push 或手动触发；`contents: read`，不挂载 Docker Socket、GPU 或宿主特权设备，不使用 Secrets、不发布镜像、不上传私有数据。FFmpeg 拉取最新 master；编码库优先兼容正式版本，保留运行时 SIMD 分派。F1 使用合成 8/10-bit SDR 样本验证 SVT-AV1、libaom、x265 编码、ffprobe、完整解码和 VMAF；不预设 AVX-512 可用。F1 Container Run 48859072146 已通过；F2-A Native Run 48861258262 已通过。F2-B 已在同一 Runner 和同一组上游源码下比较 GCC baseline/native，优化范围为 SVT-AV1 的 NATIVE=ON 和 FFmpeg C 编译的 -march=native；VMAF、APT 预编译库保持相同策略。基线模式及 Container 仍采用六组短样本。比较模式使用同一批 240 帧参考、每配置三次交替编码、统一 baseline VMAF，按实际结果分析，不强制改变默认 SIMD 上限。F2-B Run 48863534838 的 36 次编码通过，六组吞吐量差异不足 1%；默认编译保留 GCC baseline，不强制 march=native。F2-C Native SIMD 专项：同一 baseline 构建的 SVT-AV1 使用 asm=avx2/max，240 帧 8/10-bit 各三次交替对照；无 AVX-512F 时仅执行自动分派功能测试并明确标记比较跳过。F2-C Run 48906562096 全部12次编码通过，EPYC 9V74 上自动最高 SIMD 相对 AVX2 的 8/10-bit 吞吐量分别提高约8.78%和6.35%，保留自动分派，不强制 AVX-512。F2-D optimization=lto；同源同 Runner 比较 GCC baseline 与 FFmpeg --enable-lto=auto、SVT-AV1 SVT_AV1_LTO=ON，不叠加 march=native，VMAF 与 APT 库不改变优化策略，240 帧各配置三次交替、共36次编码、统一 baseline VMAF。F2-D Run 48909324866 的36次编码通过，LTO 吞吐量变化约-0.32%至+2.96%，单次编译耗时559.505s/554.984s，保留 LTO 为可选配置，默认仍为 GCC baseline + 自动 SIMD。F2-E optimization=clang；同源同 Runner 比较 GCC 与 Clang 构建 FFmpeg/SVT-AV1，不叠加 native 或 LTO，VMAF 继续使用 GCC、APT 库不变；240帧各配置三次交替、共36次编码、统一 baseline VMAF。F2-E Run 48920480243 的36次编码通过，Clang 21.1.8 对比 GCC 15.2.0 单次源码编译耗时381.592s/247.448s，编码收益约-1.10%至+2.34%；GCC baseline + 自动 SIMD 为默认，Clang 为快速构建候选，F2 编译优化专项结束。F3-A optimization=avm：同一 Native Runner 使用 AOMediaCodec/avm main 独立构建 avmenc/avmdec，先完成640x360、16帧、10-bit合成样本的 AV2 编码及独立解码，使用解码 Y4M 进行 ffprobe 和 VMAF，不假设 FFmpeg 原生 AV2 支持，不重复 F2 性能实验。F3-A-F1 Run 48935911703 首次 AV2 16帧10-bit编码及独立解码通过（AVM main 023d8d92b10a3e4fe793a9fcd609af1031c02175），IVF 37593字节、VMAF 98.246112、编码59.187s、解码0.129s，F3-A封版。F3-B/F4-A optimization=rd，共用一次 FFmpeg/AVM 构建及同一16帧640x360 10-bit Y4M；AV2 speed9 QP96/128/160 与 speed8 QP128 共4次，随后 SVT-AV1/AOM/x265 各3个CRF共9次初筛，记录原生时间、码率、体积、解码与VMAF，区分IVF与Matroska封装开销，不以短合成样本直接确定生产参数。AVM main 是开发实现，不等同固定AV2规范参考版本。F3-B/F4-A Run 48944445048 的13次编码全部通过，累计146次成功编码，F3-B参数响应封版；AV2与其余编码器VMAF范围异常分离，F4-A跨编码器评价保持PARTIAL，不认定AV2压缩优势。F4-A-F1 optimization=calibrate，仅构建FFmpeg、不构建AVM；后续新编码参数研究的测试视频按帧率×60秒计算总帧数（当前30fps×60=1800帧），保留640x360 10-bit合成参考；只编码FFV1无损Matroska和SVT-AV1 CRF30，复用输出执行Y4M自身对照、原始时间戳/按帧序号归一化/归一化后双方标记limited的VMAF、PSNR、SSIM对照，记录实际PTS、色彩范围和评价帧数；标记色彩范围不等同像素转换。F4-A-F1 Run 48946818898 的两次编码及7组评价通过，累计148次成功编码；FFV1归一化后VMAF 99.941355/PSNR inf/SSIM 1，SVT-AV1 VMAF 98.896299/PSNR 47.909746/SSIM 0.997319，明确时间戳错配根因，统一limited标记没有独立收益。F4-B1 optimization=representative：使用Xiph原始Y4M Sintel trailer 480p24（© Blender Foundation，CC BY 3.0，https://durian.blender.org/sharing/）与FourPeople 720p60（Xiph标记public domain，https://media.xiph.org/video/derf/），各三种编码器×三档CRF，共18组初筛；按有理数帧率计算min(实际源帧数,floor(FPS×60))，未知总帧数允许正常EOF且使用实际解码帧数，不循环、不补帧、不重复末帧。保持源视频原有像素格式、位深、分辨率、帧率，不默认升降位深或改变色彩信息；不支持原始格式则停止该实验，不隐式转换；记录源/输出颜色元数据，不擅自标记limited。固定帧序CFR比较统一时间基及setpts=N，实际评价帧数一致，VMAF/PSNR/SSIM、packet bytes、独立解码和编码耗时；跨位深研究独立进行，不用同CRF代替等质量比较。F4-B1 Run 48957366605 的Sintel原生8-bit 854x480 24fps 1253帧SVT-AV1三组编码及评价成功，累计151次；libaom CRF24触发av1_twopass_postencode_update统计指针断言、exit134，剩余14组未执行。F4-B1-F1 optimization=representative-retry，跳过已验收Sintel三组SVT-AV1，仅补建15组；libaom两素材统一显式-lag-in-frames 0作为前瞻统计路径兼容性候选，保留原representative入口及断言，不认定已修复或等价于原默认前瞻性能，禁止混淆两配置。F4-B1-F1 Run 48959059072 的15组补建通过，Sintel原生8-bit 854x480 24fps 1253帧、FourPeople原生8-bit 1280x720 60fps 601帧，累计166次成功编码；18组代表性视频初筛、等质量区间内对数码率插值和二维Pareto分析封版。libaom lag0兼容性通过，不认定默认前瞻缺陷已修复。F4-B3-A optimization=svt-parameters，复用同一代表性视频步骤，仅SVT-AV1；每素材固定CRF30，Preset:Tune为6:1、4:1、8:1、6:0、6:5，共10次编码含2次同Runner基准，保持原生格式及帧数硬约束；记录原生实际Tune日志、编码/解码benchmark时间和RSS、packet bytes、统一帧序VMAF/PSNR/SSIM。Tune5仅CRF与Random Access，不以单独VMAF改善认定主观质量，不重复18组历史矩阵。F4-B3-A Run 49063525354 / Job 150920465958 的7308行原始日志及10组编码全部通过，累计176次成功编码，实际SVT-AV1 v4.3.1，Preset4/Tune1较Preset6/Tune1码流节省7.89%和10.16%、编码耗时增加54.46%和50.78%；Preset8/Tune1耗时减少39.62%和48.55%、码流增加8.51%和20.79%；Tune5 VMAF增加1.742192和2.929292，FourPeople PSNR下降0.548279dB，不认定主观质量提升，F4-B3-A封版。F4-B3-B optimization=svt-equal-quality，复用原代表性视频步骤及已校准评价，每素材先执行6:1:30同Runner基准；Sintel补测4:1:31、8:1:28、6:5:36，FourPeople补测4:1:29、8:1:28、6:5:36（Preset:Tune:CRF），共六次新增编码及两次基准，不重复其他F4-B3-A实验；暂缓Tune0，按实测画质重叠区间插值，不外推，不以VMAF单指标决定Tune5价值，保留PSNR/SSIM、packet bytes、编码/解码耗时及RSS。AVM行级并行与独立位深专项保留，本轮不构建AVM、不转换位深。历史短样本模式保留原始实验规格，不重复执行；手动默认 baseline，保留 rd、avm、clang、lto、simd、compare 与 container 历史实验入口。不得修改原三个工作流以接入实验镜像。

本项目 GPT 研究仅使用 ChatGPT Chat（允许 GitHub 插件），不使用 Work/Codex 调度。GPT Commit 使用 `[gpt-chat <完整Conversation UUID>] <message>`；提交前由用户提供本对话实际UUID，不猜测、不跨会话复用；各source_id仅修改自身授权范围，基于最新main保留其他来源提交成果，不重写历史。仅 public 仓库允许执行 GitHub Actions；private 仓库不得运行 Actions，确需构建时先向用户确认在指定 public 仓库部署调用的方案、授权及数据边界。可由用户人工配置最小必要权限的跨仓库 GitHub PAT；不要求在对话中提供密钥、不默认访问私有源码或媒体、不在公开日志或产物泄露私有内容。当前公开合成样本实验不需要 PAT。采用第一性原理、质疑/删除/简化/加速/按需自动化、关键路径及最小有效实验作为灵活思考框架，不新增强制流程、不改变现有项目风格与规范。

F4-B3-B Run 49084263406 / Job 150986017505 的7124行原始日志及8组编码全部通过，累计184次；Preset4等VMAF码率区间内估算节省9.57%/8.90%，Sintel Preset8增加18.38%，三个候选未覆盖目标质量，不外推。Tune5/CRF36实际码流减少约26%，但PSNR/SSIM下降。封版通用参数研究，暂缓AVM及独立位深专项。F4-D0/D1 当前Push默认optimization=anime，仅经用户明确授权的单一Private Release输入，直接固定用户授权的Release URL、原文件名、Release ID、总大小及四个分片SHA-256，不新增配置Secret；仅由指定基线推进main的首次Push允许处理该媒体，其他运行在构建前停止；READONLY只下载，WRITEONLY只回传指定Release新成品。除用户明确要求写入源码的目标Release及源文件识别信息外，禁止公开媒体、截图、原生详细日志、凭据及其他敏感元数据。六组Preset/Tune/CRF=6/1/30、6/1/36、4/1/30、8/1/28、6/0/30、6/5/36；保留原生格式、前min(N,floor(FPS*60))帧，原片顺序合并、同一参考、帧序校准，拒绝未经授权的VFR转换、HDR和旋转处理。视频样本仅视频流，不代表全片成品；F4-D0 Run 49215844261 原生4K60/8-bit/3600帧及完整输入校验通过，F4-D1因Runner shutdown/exit143中断，累计184次不变。F4-D1-F1保持六组矩阵，P8/T1/CRF28为综合候选、T5与P6/T1/CRF36对照；FFmpeg原生progress、benchmark、编码前后/封装前统计、成品Packet字节、逐帧VMAF/PSNR/SSIM及原生日志独立保存，每组通过后立即回传证据JSON（不上传该组MP4），六组全部通过并验证证据后仅选择一个MP4：VMAF均值/P5、PSNR平均值及SSIM均不低于P6/T1/CRF30基准的候选中选成品Packet字节最少者；同字节依次比较质量指标、编码耗时、矩阵顺序。此为保守客观选择规则，非主观最优，不外推；基准始终有资格。最后回传入选MP4及集中JSON/Markdown，共9个计划附件。F4-D1-F3依据Run #17实际GitHub归一化行为，Asset Name采用源stem.av1-svt-pP-tT-crfC-firstN.mp4等确定性句点式名称，Label保留源stem[av1-svt-pP-tT-crfC-firstN].mp4等精确方括号名称；分别验收Name、Label、ID、状态、大小及SHA-256，不要求Name等于Label。仅允许覆盖Name与Label均精确匹配的本专项衍生附件；相同内容复用，否则先上传校验临时新附件，再替换指定同名旧附件并恢复规范名称，F4-D1-F4仅通过确定性文件名及expected_names()限定衍生产物同名覆盖范围，不维护历史附件ID或数量清单；不主动删除不同名称附件。测试工作流不设置Job/Step自定义超时，沿用GitHub-hosted默认360分钟Job限制，保留网络请求专项超时；失败停止、保留临时附件不自动清理，Run ID/Attempt记录在报告内。官方参考资料固定在实验工作流头部，现有评价模型不变，4K VMAF/XPSNR/CAMBI另行研究。兼容历史av1-result及方括号成品识别，原三个生产工作流YAML不变，历史附件不动，不访问其他素材或OneDrive。后续GOP/SCM/CAMBI研究另行推进。

## 媒体处理正确性

保持视频流、位深、分辨率、显示比例（尤其非方形 SAR）、音轨、帧率、时长和元数据的可追溯性。当前 AV1 工作流为受约束的逐行 SDR 4:2:0 视频处理，8/10-bit 随输入选择；不支持的字幕、旋转、HDR、音视频流不得静默丢弃。须核对 `ffprobe` / FFmpeg 实际版本、输入输出、解码完整性和报告内容；编码成功不等于主观画质无损或文件必定更小。

## 远端存储与权限

OneDrive 根目录 `ffmpeg` 为任务输入来源，处理结果可能写入 `ffmpeg-output`；运行上传、覆盖、删除、Release 发布及 Secret 变更都是独立授权事项。严禁输出 OAuth 令牌、授权文件和用户媒体的敏感信息。独立镜像实验不得访问 OneDrive、处理未明确授权的私有媒体或发布镜像。

<!-- END: PROJECT-SPECIFIC RULES -->
