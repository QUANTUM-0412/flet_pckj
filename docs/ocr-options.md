# 试卷批量数字化 OCR 方案

核对日期：2026-11-23。价格与产品能力可能调整，采购前应再次核对官方页面。

## 结论

普通 OCR 只适合提取纯文字，不能可靠恢复表格单元格、公式、插图位置和题目阅读顺序。试卷批量入库应使用“文档版面解析”模型，并同时保留：

- 结构化 JSON：题目、选项、公式、表格、图片块和置信度。
- Markdown：便于预览和人工修改。
- 原页与裁片：用于错误定位和追溯。

推荐先本机运行 PaddleOCR-VL／PP-StructureV3；如果版面特别复杂，再评估 MinerU。公式要求极高且允许上传到云服务时，可以把异常页二次送 Mathpix。

## 方案比较

### PaddleOCR-VL / PP-StructureV3

- 官方仓库采用 Apache 2.0 许可证。
- 官方说明支持文本、表格、公式和图表识别，可输出 Markdown／JSON。
- PP-StructureV3 提供文字和表格单元格坐标，适合回填题目结构及原图位置。
- 可本地部署，适合机构内部资料不离开本机的要求。
- 小型视觉语言模型资源占用相对低，但实际吞吐仍取决于 CPU／GPU。

来源：<https://github.com/PaddlePaddle/PaddleOCR>

### MinerU

- 支持 PDF、图片和多种 Office 格式。
- 官方说明覆盖复杂版面、表格、公式、插图和稳定页面／块定位。
- 支持 CPU、Apple Silicon MPS 和常见 GPU 加速。
- 默认本地解析，文档不会因为普通本地解析自动上传。
- 适合需要 Markdown、页面截图和块级裁片的导入流程。

来源：<https://github.com/opendatalab/MinerU>

### Mathpix

- 对公式、数学排版和 PDF 转 Markdown／LaTeX／JSON 较有针对性。
- 官方 API 定价（2026-11-23 页面）：
  - 图片 OCR：0–1M 张每张 USD 0.002；1M 张以上 USD 0.0015。
  - PDF／文档转换：0–1M 页每页 USD 0.005；1M 页以上 USD 0.0035。
  - 首次 API Key 一次性设置费 USD 19.99，并附 USD 29 测试额度。
- 适合公式异常页的二次处理，不适合无差别作为所有页面的第一层解析。

来源：<https://mathpix.com/pricing/api>

### Unlimited-OCR（百度）

- 用户链接的是 Unlimited-OCR 1.0：约 3B 参数、BF16、MIT 许可证。
- 官方仓库目前主推 Unlimited-OCR 2，新增长序列稀疏注意力，面向几十页到上百页的一次性解析。
- 输出带页面和版面定位标记，可进一步映射回题目、选项、表格和图片裁片。
- 官方示例主要面向 NVIDIA GPU、CUDA，提供 Transformers、vLLM 和 SGLang 部署方式；没有承诺普通 Mac CPU 可直接运行。
- 1.0 的多页／PDF 模式使用 `image_size=1024` 的 base 模式；单页可使用 gundam 裁片模式。试题里的小字号公式和复杂例图应优先逐页高分辨率处理，而不是直接整本低分辨率送入多页模式。
- 模型输出是带版面标记的长文本，仍需考试专用的后处理：拆题、选项、答案、表格、公式、图片块和置信度。

来源：

- <https://huggingface.co/baidu/Unlimited-OCR>
- <https://github.com/baidu/Unlimited-OCR>

## 成本判断

- 本地 PaddleOCR／MinerU：没有按页授权费，成本主要是机器、电力、部署和维护。
- 每月几千到几万页：本地开源方案通常更划算。
- Mathpix：1 万页约 USD 50（未含汇率和税费）；适合少量高价值、公式密集页面。
- Unlimited-OCR：模型和代码无按页授权费，但本地需要合适 GPU；显存和吞吐必须用真实试卷压测。
- 应先用真实样例做 20–50 页基准测试，再决定本地模型和硬件配置。

## 当前 Mac 部署判断

当前机器：

- Apple M2 Pro，16GB 统一内存。
- 可用磁盘约 280GB。
- 没有 NVIDIA CUDA。
- 当前项目环境未安装 PyTorch。

截至 2026-11-24，Unlimited-OCR 官方仓库仍有 Apple Silicon／MPS 相关问题：

- CPU 需要在本地修改硬编码的 CUDA 调用后才能运行。
- 社区在 M1 Pro 16GB 上实测一页约 550 秒，不适合批量。
- MPS 可能在生成过程中直接崩溃。
- MPS／CPU 的多页解析存在生成数页后输出退化的报告。

因此这台 Mac 适合运行 Flet 网站、导入任务和 OCR 客户端，不适合正式承载 Unlimited-OCR 推理服务。

推荐部署：

1. Mac 只运行现有 Flet 平台和 SQLite。
2. 试卷页面通过局域网 HTTP 发给一台 NVIDIA GPU 机器。
3. GPU 机器运行 SGLang／Docker 形式的 Unlimited-OCR。
4. 如果允许试卷上传云服务，也可以直接接百度云 OCR，从而免去本地 GPU。

参考：

- <https://github.com/baidu/Unlimited-OCR/issues/48>
- <https://github.com/baidu/Unlimited-OCR/issues/81>
- <https://github.com/baidu/Unlimited-OCR/issues/53>

## 自动导入质量门槛

不逐题人工审核时，应自动检查：

1. 题目边界、题型和选项数量是否完整。
2. 单选只能有一个正确项；多选至少有一个正确项。
3. 选项标签是否连续，答案是否能对应到具体选项。
4. 公式是否能解析为合法 LaTeX；表格是否存在断列、空单元格或异常合并。
5. 图片裁片是否完整，是否与对应题干／选项处于同一阅读区域。
6. OCR 置信度低于阈值、答案缺失、图片裁切异常时进入异常队列。

正常题目可自动进入草稿题库；只有异常项要求老师处理，避免逐题确认。
