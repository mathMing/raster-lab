# 在 Google Cloud 运行光栅实验室

GitHub Pages 上的[浏览器版](https://mathming.github.io/raster-lab/)已经可以用来做实验。浏览器本地执行 OpenCV，问答查原文，计划走规则解析。若需要让不同设备访问同一个 Python 推理服务，可以单独部署 Cloud Run。

## 资源选择

| 场景 | 建议起点 | 注意事项 |
| --- | --- | --- |
| 课堂展示、无需服务端模型 | GitHub Pages 或 Cloud Run 轻量版 | Pages 不发送图片给计算服务器。Cloud Run 会收到图片。 |
| 使用本地 Qwen 0.5B 与 BGE | Cloud Run CPU，2 vCPU、8 GiB、并发 1 起测 | 需单独准备带权重的镜像或只读挂载，逐步测试模型冷启动、内存和延迟。|
| 已有持续运行的虚拟机 | 在隔离容器内运行应用，前置 HTTPS 和访问控制 | 适合希望常驻模型的情况，需管理更新、资源和成本。 |

以上是配置建议。本项目没有测得 Google Cloud 上的推理延迟或账单。参考 [Cloud Run 内存选择](https://cloud.google.com/run/docs/configuring/services/memory-limits)、[容器规范](https://cloud.google.com/run/docs/container-contract)和[计费说明](https://cloud.google.com/run/pricing)。

## 部署轻量服务

以下为运维参考，执行会使用 Google Cloud 资源。需要自行核对项目、区域、权限、账单和数据处理要求。源码部署依赖 Cloud Run、Cloud Build 和 Artifact Registry。容器镜像、构建和出站流量等也可能产生费用。最大实例数用于约束扩容规模，不能保证账单上限。

1. 在本地解压项目，切换到含 Dockerfile 的目录，运行测试。查看 `gcloud meta list-files-for-upload` 输出，确认只上传运行文件。避免包含私密数据、个人报告和模型缓存。
2. 参考[官方源码部署步骤](https://cloud.google.com/run/docs/deploying-source-code)，启用必要服务并选定专用项目。以下为 Bash 示例，先以私有方式试运行。

```bash
export PROJECT_ID="your-project-id"
export REGION="your-region"
gcloud run deploy raster-lab --source . \
  --project "$PROJECT_ID" --region "$REGION" \
  --cpu 1 --memory 1Gi --concurrency 2 --timeout 120s \
  --min-instances 0 --max-instances 1 --no-allow-unauthenticated
```

3. 通过 Cloud Run 的已认证访问方式检查 `/health`。轻量服务应有 14 节笔记，模型字段为 false。试用一张样图，核对问答的依据，完成一次 23 分钟计划。公开服务前需独立检查访问限制、日志、图片隐私、流量配额和成本告警。
4. 实验结束后在项目中检查服务、保留镜像和构建产物，停止或清理不再需要的资源。

## 使用模型

代码中的 Dockerfile 以 `WITH_MODELS=1` 为构建参数时才安装额外依赖。它不打包权重。若要在云端进行完整模型推理，可先在受控目录运行 `prepare_models.py`，按模型条款准备本地权重，再为运行实例挂载只读的 `/srv/lab/models/bge` 和 `/srv/lab/models/qwen`。使用镜像部署时显式指定已验证的镜像版本。

Cloud Run 的 PORT 由环境注入，容器默认监听 0.0.0.0。权重按需载入，首次打开健康检查只表明发现了配置。还需实际提问并核对模型标记。最小实例为零时空闲服务可能缩容，下一次请求可能经历冷启动。若有稳定响应需求，可在核算费用后评估[最小实例设置](https://cloud.google.com/run/docs/configuring/min-instances)。
