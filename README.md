# Constructive Critic Agent

本项目按 `SPEC.md` 分 Phase 增量实现。当前只完成 Phase 0：脚手架与最小 DeepSeek 调用自测。

## 安装依赖

```bash
pip install -r requirements.txt
```

## 配置 API Key

复制 `.env.example` 为 `.env`，填入 DeepSeek API key：

```env
DEEPSEEK_API_KEY=sk-xxxxxxxx
```

API key 只从 `.env` 读取，不硬编码到代码里。

## CLI 自测

```bash
python main.py
```

Phase 0 验收标准：命令能调用 `deepseek-v4-pro`，并打印模型对一句话的回复。

## 本地 Web 页面

Web 后端与原生前端属于 Phase 3。届时启动方式为：

```bash
uvicorn serve:app --reload
```

然后访问：

```text
http://127.0.0.1:8000
```

## Golden 样例格式

`golden/examples.jsonl` 由用户维护，每行一个 JSON 对象：

```json
{"id": "ex01", "question": "我想做一个 AI 会议纪要工具，自动把会议内容变成待办和周报。"}
{"id": "ex02", "question": "我们公司想进入日本市场，先做品牌曝光还是先做渠道合作？"}
```

## 模型与成本估算

模型：`deepseek-v4-pro`（V4-Pro 强推理版）

当前规格中的估算单价（美元 / 百万 tokens，截至 2026-05）：

- 输入（缓存未命中）：0.14
- 输入（缓存命中）：0.0028
- 输出：0.28

后续 Phase 会在统一 LLM 封装中打印 token 用量并估算成本。
