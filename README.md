# 光栅实验室 · 图像处理实验复习助手

在同一张图上做对照实验、查证原理并安排复习。

[模型评测明细](project_results.json) · [轻量评测明细](offline_results.json)

[在线体验](https://mathming.github.io/raster-lab/) · [开发博客](docs/experiment-notes.md) · [试用指南](docs/testing.md) · [提交公开反馈](https://github.com/mathMing/raster-lab/issues/new?template=usability.yml) · [源代码](https://github.com/mathMing/raster-lab)

| 运行方式 | 图片运算 | 问答与计划 |
| --- | --- | --- |
| 在线体验 | 浏览器内的 OpenCV.js，无需上传照片 | 本地笔记检索、规则解析，无模型推理 |
| Python 基础版 | 本机或所连接的服务 | 关键词检索、原文摘录、规则解析 |
| 完整模型版 | Python 服务 | BGE 与词项混合检索、Qwen 选句与工具选择，输出经过校验 |

## 功能演示

![京都街景的边缘检测实验](demo/lab.png)

1. 在默认街景上固定高阈值 105，把低阈值从 45 改成 85。拖动分隔线查看屋檐，观察边缘占比，保存记录或下载 PNG。
2. 选“查看原理”，核对答案中的连通条件与下方原文。可继续问“Sobel 和 Canny 有什么区别？”或搜索实验笔记。
3. 在“降采样”笔记里选“加入复习”，用 23 分钟分 4 轮。应得到 6、6、6、5 分钟。打勾后刷新，去学习记录继续。
4. 试试“明天天气怎么样？”或“复习 Canny，2 分钟分 3 轮”。前者应提示资料不足，后者应提示轮数不合理。

[问答界面](demo/ask.png) · [计划界面](demo/plan.png) · [学习记录](demo/history.png) · [窄屏实验台](demo/mobile.png)

### 一次比较三组参数

点“查看原理”旁的“三组对照”，或滚动到实验台下方输入问题。程序支持 9 套单变量方案，每次对当前原图计算三组结果。数字来自图像处理函数。可点选结果回到主图，或导出包含固定条件的 CSV。

![同图三组阈值对照](demo/compare.png)

## 快速开始

使用 64 位 Python 3.11。先解压整个项目。Windows 可在已装好 Python 的电脑上双击 `start.cmd`，首次运行在项目下建立虚拟环境并安装基础依赖。也可进入项目目录手动执行。

```bash
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# macOS 或 Linux 用下面这行替换上一行
# source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

打开 [本机实验台](http://127.0.0.1:7867/)。端口占用时使用 `python app.py --port 7871`，再打开对应端口。按 Ctrl+C 停止。Windows 如不能激活环境，直接用 `.\.venv\Scripts\python.exe` 执行安装与启动命令。

**基础模式无需 API 密钥。** 不装模型即可处理图片、按词检索原文和按规则安排复习。这一模式不执行大模型推理。完整模式需要下面的步骤。

### 本地模型模式

在同一个虚拟环境中安装扩展依赖。首次下载需要网络和额外磁盘空间。模型权重不在代码包内。

```bash
python -m pip install -r requirements-model.txt
python prepare_models.py
python prepare_models.py --check
python app.py
```

下载脚本从 Hugging Face 获取 BGE-small-zh-v1.5 和 Qwen2.5-0.5B-Instruct，分别放到 `models/bge`、`models/qwen`。已有本地模型时跳过下载，设置 `BGE_PATH`、`QWEN_PATH` 指向各自含分词器、配置和 safetensors 权重的目录。也可用 `COURSE_MODELS` 指定两个目录的共同上级。使用 GPU 时请安装与驱动匹配的 PyTorch。

启动不会自动下载模型。第一次提问时载入权重，加载需要等待。打开 [/health](http://127.0.0.1:7867/health) 可查看配置是否被发现。实际推理方式以问答或计划下方显示为准。出现“原文摘录”或“规则解析”时，该结果未使用模型选句或提取字段。若模型文件或设备异常，检查终端日志并重启服务。

## 技术栈与实现

- Python、Flask、Waitress 提供同源接口。原生 HTML、CSS 和 JavaScript 实现交互，运行时无需前端构建工具或外部 CDN。
- OpenCV、Pillow、NumPy 负责读取、校正方向、滤波、梯度、直方图均衡和指标。实验台提供六种算法。
- 检索增强问答结合中文二元词组、术语与 BGE 向量。通过带示例的提示让 Qwen 返回句子编号，程序校验后展示原句。
- 复习计划采用固定工具流程。提取主题与预算，核对字段，再调用检索和整数分配工具。工具输出可以展开查看。
- 图像处理与问答相互独立。“查看原理”只把当前方法对应的问题带入问答，不把照片传给语言模型。

## 项目结构

| 文件或目录 | 作用 |
| --- | --- |
| app.py、start.cmd | Web 入口与 Windows 启动脚本 |
| lab.py、static/ | 图像算法、页面、图标和四张样图 |
| rag.py、data/ | 笔记切分、混合检索、依据校验和 14 节笔记 |
| agent.py | 时间解析、工具调用、分轮任务生成 |
| course_model.py、prepare_models.py | 本地推理适配和可选权重准备 |
| requirements*.txt、Dockerfile | 基础依赖、模型扩展和容器环境 |
| tests/、eval_cases.json、evaluate.py | 单元测试、浏览器流程和固定开发用例 |
| project_results.json、offline_results.json | 两种模式的逐题输出 |
| coach.py、experiments.json | 选择对照工具、校验参数和提供观察提示 |
| web/、build_pages.py | 纯浏览器模式、Web Worker 和站点构建 |
| demo/、docs/ | 截图、架构图、博客与试用说明 |

## 复现测试

```bash
python -m unittest discover -s tests -v
python app.py --evaluate
```

评测覆盖 21 道领域问答、4 道范围外问题、5 组有效计划和 4 组无效输入。结果写入**当前目录**的 `project_results.json`，保留原始结果时请在其他目录执行 `python 项目路径/app.py --evaluate`。这些题用于开发回归，不能据此估计开放场景准确率。

可选浏览器测试需要 Node.js、Chrome 和已启动的服务。在另一个终端执行以下命令，默认连接 7867。其他端口用 `BASE_URL` 指定完整地址，其他 Chromium 可执行文件用 `CHROME_PATH` 指定。测试使用新的浏览器上下文，删除操作只作用于测试上下文。

```bash
npm install --no-save --package-lock=false playwright-core@1.57.0
node tests/browser.cjs
```

### 额外的 24 组回归题

```bash
python challenge.py --mode offline --output rerun-offline.json
# 装好本地模型后执行
python challenge.py --mode model --output rerun-model.json
node tests/test_local_review.cjs
```

| 24 道题 | 修改前 | 修正后 |
| --- | --- | --- |
| 轻量模式 | [18/24](challenge_offline_before.json) | [24/24](challenge_offline.json) |
| 模型模式 | [17/24](challenge_model_before.json) | [24/24](challenge_model.json) |

首次评测后针对漏答和无依据回答修正了规则。这些结果用于回归验证，不代表独立准确率。详见[开发笔记](docs/experiment-notes.md)。

### 从源码构建浏览器版

在基础 Python 环境中，安装 Node.js 后执行以下命令。使用新的空目录作为构建目标。

```bash
npm install --ignore-scripts --no-save --package-lock=false @techstark/opencv-js@4.12.0-release.1
python build_pages.py site
python -m http.server 7875 --bind 127.0.0.1 --directory site
```

打开 [浏览器版](http://127.0.0.1:7875/)。首次加载 OpenCV.js 需要等待。使用支持 WebAssembly、Web Worker 和 OffscreenCanvas 的现代浏览器。图片在设备内计算，站点托管平台会收到常规网页访问请求。不同解码器和随机数实现可能引起细微差异。

## 容器运行

```bash
docker build -t raster-lab .
docker run --rm -p 127.0.0.1:7867:7867 raster-lab
```

模型镜像需在构建时加 `--build-arg WITH_MODELS=1`，运行时将已准备好的模型父目录以只读方式挂载到 `/srv/lab/models`。容器方案提供部署配置，本次实测采用 Windows 原生服务。对外提供服务前还需在实际主机上验证资源和并发，配置 HTTPS、访问控制、请求频率限制及日志保留策略。请求上限应允许 8 MiB 文件及表单开销。

[Google Cloud 部署说明](docs/cloud-run.md)包含模式选择、源码部署和成本提醒。

## 数据边界与改进

- 只接受静态 JPEG、PNG、WebP。文件不超过 8 MiB，总像素不超过 1600 万，单边 2 至 16384 像素。长边超过 1400 时等比缩小后计算，透明部分按白底合成。输出为工作尺寸，降采样会进一步缩小。
- Python 版本将文件发送给当前运行的服务。应用不建立图片档案。问答、计划和手动保存的实验记录保存在该浏览器，最多 50 条。记录可能包含文件名、参数和统计量。共用电脑时用完可清空，个人图片重做需重新选文件。
- 笔记范围、别名和计划练习有限，含糊表达可能被误解。计划最长 480 分钟，每轮至少一分钟。只给主题时返回要点。下一步通过陌生问题和真实试用检查错答，并补充学生容易混淆的实验条件。

原创代码按 [MIT](LICENSE) 授权。样图、图标、模型和第三方软件沿用各自的[许可及来源声明](NOTICE.md)。
