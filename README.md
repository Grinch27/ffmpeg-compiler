# ffmpeg-compiler

本项目仅保留 `main`，实现、修复与测试在主分支维护。

## GitHub Release 可选帧数 AV1 压缩与日志分析

工作流 `.github/workflows/compress-av1_ghrelease.yml` 的 `max_frames` 输入**默认为 0（完整视频全时长）**；设置正整数 N（例如 1200）时，仅压缩原视频开头连续 N 帧。每次执行一组 CRF/preset，不运行 benchmark、SSIM/VMAF。
保留原分辨率、8/10-bit、显示比例和源帧时间节奏；支持 AAC 音轨的同步拷贝。输出保留为 MP4。默认 `CRF=30`、`preset=6`。

| 工作流输入 | 默认值 | 用途 |
| --- | --- | --- |
| `release_url` | 必填 | 私有来源 Release 链接 |
| `max_frames` | `0` | `0` 完整全片；`1200` 仅压缩前 1200 帧；禁止负数 |
| `crf` | `30` | SVT-AV1 质量（1–40） |
| `preset` | `6` | SVT-AV1 速度（4–9） |

输出文件以 `av1-result-full-crf<CRF>-p<PRESET>-<run_id>-<attempt>`（全片）或 `av1-result-first<N>-crf<CRF>-p<PRESET>-<run_id>-<attempt>`（截帧）开头，全部回传同一**私有 Release**：

| 文件 | 内容 |
| --- | --- |
| `.mp4` | 全片或开头 N 帧 AV1 成品 |
| `.encode.log` | FFmpeg/SVT-AV1 版本、参数、处理信息、警告、编码耗时与资源统计 |
| `.progress.log` | 周期性 frame、fps、bitrate、total_size、speed、out_time |
| `.decode.log` | 解码过程的错误诊断 |
| `.report.json` | 探测信息、实际帧数、耗时与输出体积 |
| `.report.md` | 人工可读结果摘要 |
| `.manifest.json` | 完成标记、参数与附件清单 |

对于 `max_frames=0`，源和输出都是完整视频，可计算真实体积变化；对于 `max_frames>0`，输出仅为开头 N 帧，不能拿完整源文件大小直接计算压缩率。
采用 `READONLY`（私有源仓库读取权限）、`WRITEONLY`（私有源仓库读写权限）两个 Actions Secrets，编码进程不接收令牌；不覆盖原始附件，不创建公开 Artifact。分片校验和原始文件校验沿用当前代码。短片段模式要求原文件大小加 2 GB 工作空间；全片模式恢复原有的约 `4 × 源文件大小 + 1.9 GB` 磁盘预检。工作流最长 350 分钟，完整编码可能耗费较多 Actions 配额。
媒体处理仅支持原项目现行 SDR 4:2:0 8/10-bit、AAC 约束；不支持的 HDR、字幕和非 AAC 音轨会明确失败。完整画质是否可接受仍需要对成品进行主观审片。

## 工作流清单

- `build-ffmpeg.yml`：源码编译、CI 和定时构建。
- `compress-av1.yml`：OneDrive 转码，保持原有全片行为。
- `compress-av1_ghrelease.yml`：私有 Release 全时长（默认）或前 N 帧 AV1 编码、日志及成品回传。
- `(ffmpeg-image)test.yml`：独立 Runner 专用 FFmpeg 镜像构建与合成样本编码实验。

## 用户视频 → AV1 MP4

OneDrive 部署全过程见 [docs/onedrive-setup.md](docs/onedrive-setup.md)。唯一来源为 OneDrive，在 action job 内逐个下载、压缩 `od:ffmpeg` 直接子视频文件，并回传 `od:ffmpeg-output/<run_id>-<attempt>-<随机后缀>/`，不使用 Artifact 中转；本地授权入口 `bash scripts/connect_onedrive.sh`。需要先由本人完成微软浏览器授权并设置专用 Secret。

独立工作流 `.github/workflows/compress-av1.yml` 仅支持 **OneDrive 根目录 ffmpeg 批处理**，
输出 AV1 MP4（随原视频保持 8/10-bit）、压缩报告和日志，不重复编译 FFmpeg。
参考 U-Boot All in One 的 `runner-image → action` 结构，不引入 toolchain。
`runner-image` 在 `ubuntu-latest` 上调用 `Grinch27/github-actions/.github/actions/resolve-runner-image@main`，
从 GitHub 官方 runner 列表选取最高版本 Ubuntu x64 标签；解析失败时该 Action 回退到 `ubuntu-latest`。
`action` 使用解析结果运行，系统镜像版本和 CPU 信息保存在 `runtime/runner.log`。
工作流沿用现有 `permissions: write-all`。每次从 Docker Hub 拉取 `linuxserver/ffmpeg:latest`，
本次所有 ffmpeg/ffprobe 调用均固定使用刚拉取的 image ID，不使用 runner 的 APT FFmpeg。
镜像是 LinuxServer.io 维护的第三方构建。报告包含 image ID、RepoDigests、FFmpeg 和 SVT-AV1 版本。
容器内只执行媒体命令，Python 留在 runner；无需镜像预装 Python。输入只读挂载，输出单独可写，编码容器禁用网络。

### 测试输入

- 当前输入：OneDrive 根目录 `ffmpeg/110594-1080p.mp4`；19,439,290 字节。
- 约 90 秒、1502×1080、30 fps、H.264 + AAC；SAR `31279:30892`，不能强制改为方形像素。

### 运行与下载

1. 工作流部署到默认分支后，进入 Actions → Compress Video to AV1 MP4 → Run workflow。
2. 填写 `max_files`、`crf`、`preset`，建议先用 `crf=30`、`preset=6`。
3. OneDrive 成品和单文件报告直接回传 ffmpeg-output 的独立运行目录，读回校验通过后才报告成功。也可从运行页面下载 `av1-mp4-<run_id>-<attempt>` 和 `av1-report-<run_id>-<attempt>`。
4. Summary 展示体积、节省比例、编码耗时和验证结果；成品、报告和日志 Artifact 均保存 3 天。
   此设置适用于后续上传，不会修改既有 Artifact 的到期时间。

后续输入直接上传到 OneDrive 根目录 `ffmpeg`。工作流从该目录下载，完成后回传根目录 `ffmpeg-output`。
授权使用 rclone 内置应用；需 `Files.ReadWrite offline_access User.Read`，详见部署指南。

### 支持范围和质量边界

- 单视频流、逐行 SDR 4:2:0，支持无音轨或多个 AAC 音轨，音频直接复制。
- 位深随源：`yuv420p` → 8-bit AV1；`yuv420p10le` → 10-bit AV1，验证输出位深一致。
- 保留分辨率、帧时间节奏、显示比例、元数据和章节；HDR、旋转/附加视频 side data、
  字幕、数据流、非 AAC 音频明确失败，避免静默丢弃或未经确认转换。
- CRF 1–40，preset 4–9；CRF 越低通常越大，preset 越低通常越慢。
- 默认 CRF 30 / preset 6 是画质优先的起点，有损转码不保证缩小，也不保证肉眼无损。
- 报告检查 AV1、分辨率、平均帧率、SAR、解码帧数、音轨参数、时长差≤0.1秒和完整解码。
  不含 VMAF/SSIM；最终画质需要观看成品确认。
- 输入小于 2 GiB；下载前检查磁盘；编码步骤限时 310 分钟，整个 job 限时 350 分钟。
  文件过大、下载失败、输入不支持或编码失败时退出非零；未验证的 partial 文件不上传为成品。
- GitHub 托管运行时长、Artifact 存储和权限仍受账户配额限制。

### 本地执行

依赖 Python 3、带 `libsvtav1` 的 FFmpeg 和 ffprobe，无 Python 第三方依赖。
输出目录必须不存在，避免覆盖旧结果。

```bash
python3 scripts/compress_av1.py /path/to/input.mp4 --output-dir /path/to/new-output --crf 30 --preset 6 --threads 4
```

`report.json` 保存输入/输出探测结果及 FFmpeg 版本；`encode.log` 包含 SVT-AV1 实际版本。
本地测试不能替代 GitHub runner 实际运行验证。

## FFmpeg 源码编译

统一入口 [build-ffmpeg.yml](.github/workflows/build-ffmpeg.yml)，保留原生 Runner 和 `ubuntu:devel` 容器两条路线，共享输入、Runner 解析和相同构建步骤。无需独立的调用、CI 或定时工作流。

| 触发 | 行为 |
| --- | --- |
| 手动 / `workflow_call` | `route=container`（默认）、`native` 或 `both` |
| 修改编译工作流的 main Push / 指向 main 的 PR | 同时验证两条编译路线，默认不发布 |
| 每日 UTC 20:00（北京时间次日 04:00） | 仅容器编译上游 `master`，不发布 |
| `repository_dispatch` | 默认容器编译一次，不重复触发多个入口 |

媒体脚本、视频处理工作流及文档修改不触发源码编译。`repo_url`、`ffmpeg_branch`、`test_seconds`（默认 8 秒）、`runner_image`、`custom_env` 和 `create_release` 输入继续保留。URL 仍接受 gitweb/shortlog 形式，`masterd` 分支名纠正为 `master`。除引导 Job 外沿用动态 Runner，容器发行版保持 `ubuntu:devel`。

`create_release` 默认 false。发布时只允许选择单条路线，避免两条路线写入同名 Release 附件。构建保留安装压缩包、SHA-256、AV1 合成样本指标、构建日志及失败摘要；Artifact 保留期沿用 14 天。编译产生的合成样本测试，与真实私有视频的质量验收分开判断。

## Runner 专用 FFmpeg 编码环境

[(ffmpeg-image)test.yml](.github/workflows/%28ffmpeg-image%29test.yml) 采用 Native-first、Container-optional。相关文件 main Push 和手动触发默认 `route=native`，在动态 Ubuntu x64 Runner 直接安装依赖、编译和运行，安装目录为 `$RUNNER_TEMP/ffmpeg-install`；手动 `route=container` 保留 `ubuntu:devel` + Docker Buildx `--load` + 原生 Docker Run 对照路线。两条路线共享构建脚本和编码参数，FFmpeg 每次拉取最新 master。SVT-AV1 v4.3.1 和 VMAF v3.2.0 从上游源码构建，AOM、x265、x264、dav1d 使用 Ubuntu 开发包（运行阶段复用这些包，避免滚动 SONAME 名称）。保留运行时 SIMD 分派，不强制 `-march=native` 或 AVX-512。

F1 合成参考为 1280×720、30 fps、60 帧 FFV1，分别为 8-bit 和 10-bit（由合成测试源转换，不代表真实 10-bit 摄影素材）。SVT-AV1 CRF 30/preset 6、libaom CRF 30/cpu-used 6、x265 CRF 24/medium 各执行两组，记录耗时、实际输出字节数、帧数、位深、编解码和 VMAF。不同编码器 CRF 不等价；本阶段仅验证功能，不评定最佳压缩参数。F1 Container [Run 48859072146](https://github.com/Grinch27/ffmpeg-compiler/actions/runs/48859072146) 已通过全部六组编码及 VMAF，作为历史对照基线。F2-A Native [Run 48861258262](https://github.com/Grinch27/ffmpeg-compiler/actions/runs/48861258262) 已通过。F2-B `optimization=compare`（仅 Native 路线）：同一 Runner 克隆一次源码，两个独立安装目录分别构建 GCC baseline 与 native（SVT-AV1 `NATIVE=ON`、FFmpeg `--extra-cflags=-march=native`）。VMAF 保持基线编译配置，AOM/x265/x264/dav1d 使用同一批 APT 包，不是本轮重新优化对象。比较模式生成同一批 240 帧 720p 8/10-bit 参考视频，每个编码器/位深/配置重复三次，交替顺序，共 36 次编码，统一 baseline VMAF 评估。F2-B [Run 48863534838](https://github.com/Grinch27/ffmpeg-compiler/actions/runs/48863534838) 已通过 36 次实验；六组中位吞吐量差异均不足 1%，默认编译保留 GCC baseline。F2-C `optimization=simd`：仅 Native SIMD 模式使用同一 baseline 构建，通过 SVT-AV1 `asm=avx2` 与 `asm=max` 对比实际运行时分派，240 帧 8/10-bit 各三次，最多 12 次编码；无 AVX-512F 时跳过比较、仅执行两次自动分派功能测试。SIMD 模式不重复 AOM/x265 测试。[Run 48906562096](https://github.com/Grinch27/ffmpeg-compiler/actions/runs/48906562096) 12 次编码通过；EPYC 9V74 自动 SIMD 相对 AVX2 的 8/10-bit 吞吐量收益约8.78%和6.35%，保留自动分派。F2-D `optimization=lto`，比较同源 GCC baseline 与 FFmpeg `--enable-lto=auto`、SVT-AV1 `SVT_AV1_LTO=ON`；不叠加 march=native，不重新优化 APT 库或 VMAF，240 帧、每配置三次交替、共36次编码、统一 baseline VMAF。F2-D [Run 48909324866](https://github.com/Grinch27/ffmpeg-compiler/actions/runs/48909324866) 36 次编码通过，吞吐量变化约−0.32%至+2.96%，编译耗时559.505s/554.984s，保留 LTO 为可选配置。F2-E `optimization=clang`；在同一 Runner 比较 GCC/Clang 源码构建 FFmpeg 和 SVT-AV1，VMAF 仍使用 GCC，APT 库不变，不叠加 native 或 LTO，240帧每配置三次交替、共36次编码、统一 baseline VMAF。F2-E [Run 48920480243](https://github.com/Grinch27/ffmpeg-compiler/actions/runs/48920480243) 36 次编码通过；Clang 21.1.8 单次源码编译耗时247.448s，GCC 15.2.0 为381.592s，编码收益约−1.10%至+2.34%。默认仍为 GCC baseline + 自动 SIMD，Clang 保留为快速构建候选。F3-A `optimization=avm`，从 AOMediaCodec/avm main 独立构建 avmenc/avmdec，使用16帧640×360 10-bit Y4M 完成 AV2 独立编码、解码、帧数/位深检查及 VMAF；不假设 FFmpeg 原生 AV2 支持，本阶段仅验证功能，不与 AV1 的不同样本直接比较。F3-A-F1 [Run 48935911703](https://github.com/Grinch27/ffmpeg-compiler/actions/runs/48935911703) 独立 AV2 10-bit 编解码通过，37593字节、VMAF 98.246112、编码59.187s、解码0.129s。F3-B/F4-A `optimization=rd`，一次构建共用16帧640×360 10-bit Y4M：AVM speed9 QP96/128/160、speed8 QP128；SVT-AV1/AOM CRF24/30/36，x265 CRF18/24/30，共13次编码初筛，统一 VMAF。报告 AVM 原生码率、FFmpeg 视频 packet bytes 及各文件体积，区分容器开销；短合成样本仅定位参数区间，不作生产编码结论。AVM main 不等同固定 AV2 规范参考版本。F3-B/F4-A [Run 48944445048](https://github.com/Grinch27/ffmpeg-compiler/actions/runs/48944445048) 全部13次编码通过，累计146次成功编码；跨编码器VMAF出现异常断层，F4-A评价保持PARTIAL。F4-A-F1 `optimization=calibrate`，仅构建FFmpeg，后续新参数研究按视频帧率×60秒计算编码帧数（当前30fps、1800帧）；640×360 10-bit Y4M仅编码FFV1无损和SVT-AV1 CRF30，复用产物对照原始时间戳、按帧序号对齐及limited元数据标记，报告VMAF、PSNR、SSIM和评价帧数。F4-A-F1 [Run 48946818898](https://github.com/Grinch27/ffmpeg-compiler/actions/runs/48946818898) 两次编码及7组评价通过；统一帧序时间戳后FFV1无损VMAF 99.941355、PSNR inf、SSIM 1，SVT-AV1 VMAF 98.896299、PSNR 47.909746、SSIM 0.997319，limited标记无独立收益。F4-B1 `optimization=representative`：Xiph [Sintel trailer 480p24](https://media.xiph.org/video/derf/y4m/sintel_trailer_2k_480p24.y4m.xz)（© Blender Foundation / www.sintel.org，[CC BY 3.0](https://durian.blender.org/sharing/)）与 [FourPeople 720p60](https://media.xiph.org/video/derf/y4m/FourPeople_1280x720_60.y4m)（[public domain](https://media.xiph.org/video/derf/)），保留源视频像素格式/位深/分辨率/帧率，记录颜色元数据；编码帧数为min(源实际总帧数,floor(有理数FPS×60))，总帧数未知允许正常EOF，不循环、不补帧。每素材SVT-AV1/libaom/x265各3个CRF，共18组，统一帧序评价VMAF/PSNR/SSIM及视频packet bytes，记录独立编码/解码耗时；F4-B1 [Run 48957366605](https://github.com/Grinch27/ffmpeg-compiler/actions/runs/48957366605) Sintel三组SVT-AV1通过（原生8-bit、854×480、24fps、1253帧），累计151次；libaom CRF24发生统计指针断言exit134。F4-B1-F1 `optimization=representative-retry`，仅补建15组未通过实验，跳过已验收Sintel SVT-AV1；libaom两素材统一 `-lag-in-frames 0` 作为前瞻统计路径兼容候选，明确记录配置，不代表默认前瞻压缩性能，保留原实验入口。F4-B1-F1 [Run 48959059072](https://github.com/Grinch27/ffmpeg-compiler/actions/runs/48959059072) 15组补建全部通过，累计166次成功编码；Sintel原生8-bit 854×480 24fps 1253帧、FourPeople原生8-bit 1280×720 60fps 601帧，18组初筛及等质量插值/Pareto分析封版，lag0兼容通过但默认前瞻缺陷未解决。F4-B3-A `optimization=svt-parameters`，复用原代表性视频步骤，仅SVT-AV1，每素材固定CRF30，Preset/Tune依次为6/1、4/1、8/1、6/0、6/5，共10次编码（含2次同Runner基准）；保留源格式与帧数，记录实际Tune、VMAF/PSNR/SSIM、packet bytes、编码/解码耗时及RSS。F4-B3-A [Run 49063525354](https://github.com/Grinch27/ffmpeg-compiler/actions/runs/49063525354) 10组全部通过，累计176次成功编码，Preset4具有码流节省候选价值、Preset8具有吞吐量候选价值、Tune5显著提高VMAF但FourPeople PSNR下降，F4-B3-A封版。F4-B3-B `optimization=svt-equal-quality`，每素材以Preset6/Tune1/CRF30为同Runner基准，Sintel补测4/1/31、8/1/28、6/5/36，FourPeople补测4/1/29、8/1/28、6/5/36（Preset/Tune/CRF），共8次编码（6个新增采样点及2个基准）；复用原生格式、帧数及评价规则，暂缓Tune0，仅在实测画质覆盖区间内插值，结合PSNR/SSIM评价Tune5，不重复18组历史实验。不构建AVM，不将8→10-bit混入默认比较，另行研究位深效应。历史短样本实验入口不变，手动默认 `optimization=baseline` 或 `route=container` 保留 60 帧六组功能测试。通用实验的构建和样本仅存在本次Runner，不发布、不上传Artifact、不访问私有媒体或OneDrive。F4-B3-B [Run 49084263406](https://github.com/Grinch27/ffmpeg-compiler/actions/runs/49084263406) 8组通过，累计184次成功编码。F4-D0/D1 Push默认 `optimization=anime`，仅处理用户授权的一个Private Release；直接固定经用户授权的Release URL、源文件名、Release ID、总大小和四个分片SHA-256，不新增配置Secret；仅由指定基线推进main的首次Push生效，使用现有READONLY/WRITEONLY分离读取和回传。六组原生前60秒视频流实验，顺序合并、完整校验、保留原生格式及实际帧数；F4-D0 [Run 49215844261](https://github.com/Grinch27/ffmpeg-compiler/actions/runs/49215844261) 原生4K60/8-bit/3600帧素材验收通过，F4-D1因Runner shutdown/exit143中断。F4-D1-F1复用原六组矩阵，逐组保存原生progress、编码前后/封装前统计、成品Packet统计、逐帧VMAF/PSNR/SSIM及完整原生日志，独立验收并回传6份证据JSON；全部完成后只上传一个入选MP4和两份集中报告，共9个计划附件，仅回传原Private Release。入选规则为相对P6/T1/CRF30基准VMAF均值/P5、PSNR平均值、SSIM均不下降的候选中成品Packet字节最少者，同字节按质量指标、编码时间及矩阵顺序决胜；不宣称主观最优。F4-D1-F3依据Run #17实际归一化行为，文件名采用 `source.av1-svt-p6-t1-crf30-firstN.mp4` 等确定性名称，Label保留 `source[av1-svt-p6-t1-crf30-firstN].mp4` 等规范名称；分别验收Name、Label、ID、状态、大小及SHA-256，仅允许覆盖Name与Label均精确匹配的本专项衍生附件，相同内容复用，否则先上传并校验新文件再替换；F4-D1-F4仅通过确定性文件名和expected_names()限定衍生产物同名覆盖范围，不维护历史附件ID或数量清单，不删除其他名称的附件；取消测试工作流全部Job/Step自定义超时，沿用GitHub-hosted默认360分钟Job限制，保留网络请求专项超时。凭据、配置或精确命名校验失败则停止，不自动清理临时附件；Run ID及Attempt保存在报告。原三个生产工作流不变，官方技术资料固定在实验工作流头部。AV2/AVM 和完整参数研究按实际结果推进；Docker 封装不是强制前置条件。
