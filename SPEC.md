# SPEC.md — 精简版决策智能体 (Constructive Critic Agent)

> 这份文档是给编码 agent（Claude Code / Codex）的唯一权威规格。
> 请严格按本文件实现，不要自行更改技术栈或扩大范围。
> 按第 8 节的 Phase 0 → 4 增量交付，**每个 Phase 跑通并经我确认后再进下一个**。

---

## 0. 给编码 agent 的话（先读这段）

- 你的任务：把一个把用户想法转化为「批判 + 延展 + 双方案 + 可执行计划」的智能体实现出来。
- 你负责：写代码、接 API、做 JSON 解析与校验、写重试逻辑、包界面、记录成本、写 README。
- 你**不要**做的：不要引入数据库、向量库、RAG、Docker、多代理框架；不要换 SDK；不要把项目拆成复杂的包结构（除非本文件明确要求）；不要一次性生成全部代码——按 Phase 增量来。（Phase 3 会有一个极简 FastAPI 后端 + 原生静态前端，这是允许且必须的，见第 12 节。）
- 任何架构层面的不确定，停下来问我，不要自己拍板。

---

## 1. 项目目标

一个**本地运行**的小程序：接收用户用自然语言描述的想法/问题，调用 DeepSeek 产出一份结构化的「决策合同」（包含批判、延展、常规与非常规两条路径、可执行计划），再用一次轻量调用做验证，最后以可读的中文呈现给用户。**不联网、不持久化、不微调。**

核心价值：敢批判（指出真风险而非套话）、会延展（推断真实意图、给非显然替代）、能落地（每个方案都有 owner/成本/时限/kill 条件）。

---

## 2. 技术栈（已锁定，不要改）

- **Python** 3.10+
- **LLM 调用**：官方 `openai` SDK，但 `base_url` 指向 DeepSeek：`https://api.deepseek.com`（DeepSeek 是 OpenAI 兼容格式，无需学新 SDK）
- **模型**：主力与验证器都用 `deepseek-chat`（即 DeepSeek-V4-Flash 非思考模式）
- **数据校验**：`pydantic` v2
- **配置**：`python-dotenv`，API key 从 `.env` 读，**绝不硬编码**
- **后端**：极简 `FastAPI` + `uvicorn`，只暴露一个 `POST /analyze` 端点并托管静态前端（API key 留在后端，**前端绝不直连模型**）
- **前端**：单页 `index.html` + `style.css` + `app.js`，**纯原生、无构建步骤**；字体走 Google Fonts CDN
- **CLI**：保留 `main.py` 命令行作为开发自测路径
- **明确不用**：数据库 / 向量库 / RAG / Docker / React・Vue 等需要构建的前端框架 / 任何 agent 编排框架

---

## 3. 文件结构

```
critic-agent/
├── .env.example          # API key 模板
├── requirements.txt
├── README.md
├── prompts.py            # 系统提示与验证器提示（中文常量）
├── contract.py           # pydantic 数据契约
├── llm.py                # DeepSeek 客户端封装：调用、JSON 解析、重试、成本记录
├── pipeline.py           # 核心管线：generate -> validate -> (rewrite) -> render
├── render.py             # CLI 用：把 DecisionContract 漂亮地打印到终端
├── main.py               # CLI 入口（开发自测用）
├── serve.py              # FastAPI 后端：POST /analyze + 托管静态前端 (Phase 3)
├── web/                  # 前端 (Phase 3，见第 12 节)
│   ├── index.html
│   ├── style.css
│   └── app.js
└── golden/
    └── examples.jsonl    # 我自己维护的 20 条黄金样例（你只需建空文件 + 给出格式）
```

---

## 4. 数据契约（contract.py）

用 pydantic v2 实现以下模型。这是整个系统的硬骨架，字段名不要改。

```python
from pydantic import BaseModel, Field
from typing import List, Literal

class ProblemFrame(BaseModel):
    user_goal: str                                  # 用户表面说的目标
    inferred_goal: str                              # 推断出的真实优化目标
    constraints: List[str] = Field(default_factory=list)
    assumptions: List[str] = Field(default_factory=list)
    missing_info: List[str] = Field(default_factory=list)

class Critique(BaseModel):
    advantages: List[str]                           # 3-5 条真实优势
    disadvantages: List[str]                        # 3-5 条最致命缺点/隐含假设
    hidden_risks: List[str] = Field(default_factory=list)
    strongest_objection: str                        # 反对者最强的一句论点

class Extensions(BaseModel):
    really_optimizing_for: str
    alternative_framing: str                        # 1 个自然但非显然的替代视角
    counterfactuals: List[str] = Field(default_factory=list)  # 如预算减半/时间减半

class SolutionPath(BaseModel):
    label: Literal["conventional", "unconventional"]
    steps: List[str]
    cost_band: str
    time_horizon: str
    why_it_might_work: str
    why_it_might_fail: str

class RecommendedPlan(BaseModel):
    decision: str
    next_7_days: List[str]
    next_30_days: List[str]
    kill_criteria: List[str]
    metrics: List[str]

class Evidence(BaseModel):
    grounded_facts: List[str] = Field(default_factory=list)
    uncertain_points: List[str] = Field(default_factory=list)

class DecisionContract(BaseModel):
    problem_frame: ProblemFrame
    critique: Critique
    extensions: Extensions
    solution_paths: List[SolutionPath]              # 至少 2 条：1 conventional + 1 unconventional
    recommended_plan: RecommendedPlan
    evidence: Evidence
```

---

## 5. 核心管线（pipeline.py）

```
用户输入 question
  └─> generate():  调 deepseek-chat，system=SYSTEM_PROMPT，user=question，JSON 模式
        └─> 解析为 dict，用 DecisionContract 校验
              ├─ 校验失败 -> 把错误信息回传模型，重试 1 次；仍失败则抛出友好错误
              └─ 校验成功 -> 得到 contract
  └─> verify(contract): 调 deepseek-chat，输入 contract 的 JSON，输出 "PASS" 或不达标字段列表
        ├─ PASS -> 进入渲染
        └─ 不达标 -> 把不达标项作为反馈，让 generate 重写 1 次（最多 1 次），然后直接进入渲染
  └─> render(contract): 输出可读中文（见第 6 节渲染要求）
```

约束：
- 每次用户请求，LLM 调用次数上限 = 生成最多 2 次 + 验证 1 次 = 3 次，防止失控刷 token。
- 所有 LLM 调用走 `llm.py` 的统一封装，统一打印 token 用量与估算成本。

---

## 6. 运行时提示词（prompts.py，中文常量）

```python
SYSTEM_PROMPT = """你是"建设性反对者 + 方案设计师 + 现实校验员"。
把用户的想法转化为经过批判、扩展、比较并可执行的建议。

硬性要求：
1. 先重构用户的真实目标与约束，区分"表面说的"和"实际在优化的"。
2. critique.advantages 给 3-5 条真实优势，critique.disadvantages 给 3-5 条最致命的缺点或隐含假设，不要凑数。
3. 必须给出至少一条 label 为 "conventional" 的路径和一条 label 为 "unconventional" 的路径，
   每条都写明 why_it_might_work 和 why_it_might_fail。
4. 涉及现实事实的结论，要么放进 evidence.grounded_facts，要么明确标注为 assumption / uncertain_points，
   不要把猜测当事实陈述。
5. recommended_plan 必须包含具体的 next_7_days、next_30_days、可量化的 metrics 和明确的 kill_criteria。
6. 如果用户信息不足，把缺的关键字段放进 problem_frame.missing_info，但仍然基于合理假设给出完整方案，不要拒答或拖延。
7. 不要输出你的原始内部推理，只输出结论性内容。
8. 只输出一个合法 JSON 对象，结构严格符合给定的 schema，不要有任何 JSON 之外的文字、不要用 markdown 代码块包裹。
"""

VERIFIER_PROMPT = """你是严格的质量审查员。下面是一份决策合同的 JSON。请检查：
- 每条 solution_path 是否有可执行的 steps、cost_band、time_horizon？
- recommended_plan 是否同时包含可量化的 metrics 和明确的 kill_criteria？
- 是否存在"把假设当事实陈述"的情况（本该进 assumptions/uncertain_points 的内容却写成了确定结论）？
- critique 是否指出了真正的风险，而不是空泛套话？

如果全部达标，只回复一个词：PASS
否则，用简短中文列出每一条不达标项（每行一条），不要输出其他内容。
"""
```

> 注：系统提示用中文，因为终端用户用中文交互，DeepSeek 应以中文产出内容。字段名（key）保持英文。

**呈现顺序（前端 `app.js` 与 CLI `render.py` 共用这套信息架构，视觉实现见第 12 节）**：不要把原始 JSON 直接丢给用户，按以下顺序组织内容：
1. 「我理解你真正想优化的是……」（inferred_goal + really_optimizing_for）
2. 「先批判」：列优势、缺点、最强反对意见
3. 「换个角度」：alternative_framing + counterfactuals
4. 「两条路径」：常规 vs 非常规，各含成功/失败条件
5. 「我的建议」：decision + 本周/本月动作 + 指标 + kill 条件
6. 「不确定的地方」：uncertain_points（如有）

---

## 7. DeepSeek 接入要点（llm.py）

- 客户端：`OpenAI(api_key=os.getenv("DEEPSEEK_API_KEY"), base_url="https://api.deepseek.com")`
- 模型名：`deepseek-chat`
- JSON 输出：在请求里设 `response_format={"type": "json_object"}`。
  **重要**：DeepSeek 的 JSON 模式只保证返回合法 JSON，**不保证符合我们的 schema**。
  所以必须在解析后用 `DecisionContract` 校验；校验失败时把 pydantic 的报错文本作为一条 user 消息回传，让模型修正并重试 1 次。
- 重试 / 超时：网络错误用指数退避重试最多 2 次；单次请求超时设 60 秒。
- **成本记录**：每次调用打印 `usage`（prompt_tokens / completion_tokens）并按下列单价估算累计花费（单位：美元 / 百万 tokens，截至 2026-05，价格可能变动，写成常量便于以后改）：
  - 输入（缓存未命中）：0.14
  - 输入（缓存命中）：0.0028
  - 输出：0.28
  - 用 `usage` 中的 cache 命中字段（若有）区分；拿不到就按缓存未命中估算。

---

## 8. 增量构建步骤（按 Phase 交付，逐个确认）

**Phase 0 — 脚手架**
- 建好文件结构、`requirements.txt`、`.env.example`、README 骨架。
- 写一个最小脚本：读 `.env` 里的 key，调一次 `deepseek-chat` 打印回复。
- 验收：`python main.py` 能成功打印模型对一句话的回复。

**Phase 1 — 数据契约 + 结构化生成**
- 实现 `contract.py`（第 4 节）和 `prompts.py`（第 6 节的 SYSTEM_PROMPT）。
- 实现 `generate()`：JSON 模式调用 → 解析 → `DecisionContract` 校验 → 失败重试 1 次。
- 验收：给定一个示例问题（见第 9 节），返回一个通过校验的 `DecisionContract` 对象，至少含 1 条 conventional + 1 条 unconventional 路径。

**Phase 2 — 验证器 + 重写闭环**
- 实现 `verify()`（用 VERIFIER_PROMPT），输入 contract 的 JSON，输出 PASS 或不达标列表。
- 在 `pipeline.py` 中接入：不达标则带反馈重写 1 次（最多 1 次），然后进入渲染。
- 验收：对一个故意写得模糊的输入，验证器能指出缺失（如缺 kill_criteria）并触发一次重写。

**Phase 3 — 后端服务 + 可视化前端**
- 实现 `serve.py`：FastAPI 暴露 `POST /analyze`（入参 `{"question": "..."}`，调用 pipeline，返回**校验过的 DecisionContract JSON**），并用 StaticFiles 托管 `web/`。
- 实现 `web/` 前端：**严格按第 12 节《前端设计指导》**实现 `index.html` + `style.css` + `app.js`，含输入区、加载状态、按信息架构排版的结果渲染。
- 保留 `main.py` CLI 与 `render.py` 作为自测路径。
- 验收：浏览器打开本地页面，输入问题，看到带加载动画的、按设计稿排版的完整结果；手机窄屏也能正常阅读（两栏路径自动堆叠）。

**Phase 4 —（可选）成本日志 + 评测脚本**
- 完善成本累计打印。
- 写一个简单脚本：读 `golden/examples.jsonl` 里的问题逐条跑，把输出存下来供我人工打分。
- 验收：能批量跑完 golden 样例并保存结果。

---

## 9. 验收标准与测试

**golden/examples.jsonl 格式**（我会自己填 20 条，你只需建空文件并在 README 写明格式）：
```json
{"id": "ex01", "question": "我想做一个 AI 会议纪要工具，自动把会议内容变成待办和周报。"}
{"id": "ex02", "question": "我们公司想进入日本市场，先做品牌曝光还是先做渠道合作？"}
```

**人工评分维度**（我来打分，你只需保证输出结构完整以便我评）：
- 批判是否指出了真正的风险（而非套话）
- 是否给出了真正"非显然"的替代视角
- 两条路径是否都可执行、条件清晰
- recommended_plan 是否每项都有 owner 意味的动作 + 可量化指标 + kill 条件

目标线：在 20 条样例上，「批判有洞察 + 方案可直接执行」的比例 ≥ 60%。

---

## 10. 明确不做的范围（Out of Scope）

不要实现：联网搜索 / RAG / 向量检索 / 数据库 / 用户账号 / 多轮记忆持久化 / 微调 / 多代理 / 鉴权 / 需要构建步骤的前端框架（React、Vue、打包工具等）。这些都是后续版本的事，**本次一律不做**。（用于本地运行的极简 FastAPI + 原生静态前端不在禁止之列，它是 Phase 3 的正式产物。）

---

## 11. 环境与依赖

`requirements.txt`：
```
openai>=1.0
pydantic>=2.0
python-dotenv>=1.0
fastapi>=0.110
uvicorn>=0.29
```

`.env.example`：
```
DEEPSEEK_API_KEY=sk-xxxxxxxx
```

README 需写明：如何装依赖、如何填 key、如何用 CLI 跑、如何启动本地 Web 页面（`uvicorn serve:app --reload` 后访问 `http://127.0.0.1:8000`）、当前模型单价与成本估算说明。

---

## 12. 前端设计指导（Phase 3 必读）

整体定位：这**不是聊天机器人气泡界面**，而是一份**「决策内参 / 分析备忘录」**。用户读到的东西应该像一份排版考究的智囊机构简报——冷静、克制、有判断力，呼应「建设性反对者」这个人格。坚决避免常见 AI 风格：紫色渐变、圆乎乎的聊天气泡、Inter / Roboto 字体、卡通插画、彩虹色按钮。

### 12.1 美学方向：Editorial / 决策内参
暖白纸张底 + 墨黑文字 + 一个**果断的红**作为唯一强调色（只用于「批判 / 风险 / 否决线」这类需要警醒的内容），以墨绿作克制的次强调（用于「洞察 / 替代视角」，与红形成冷暖对照）。大量留白、清晰栏宽、发丝分隔线——信息组织得像一份文件，而不是一堆塑料卡片。

### 12.2 颜色（写进 `:root` CSS 变量，全程只用变量，不要散落硬编码色值）
```css
:root{
  --paper:    #F5F1E8;  /* 纸张底，整页主背景 */
  --surface:  #FBF9F3;  /* 区块/卡片底，略亮于纸张 */
  --ink:      #1B1814;  /* 主文字，暖黑 */
  --ink-soft: #5C564B;  /* 次要文字 */
  --line:     #D9D2C2;  /* 发丝分隔线 */
  --accent:   #C0392B;  /* 果断红：批判 / 风险 / kill 条件 */
  --accent-2: #2F5D62;  /* 松墨绿：洞察 / 替代视角 */
  --gold:     #A9802E;  /* 极少量金：仅用于「最终建议」点睛 */
}
```
面积分配：纸 + 墨占 90% 以上，红只在风险/批判/kill 处「点」出来，**不要整块铺红**。

### 12.3 字体（Google Fonts CDN）
- **标题 / 展示**：拉丁字母用 `Fraunces`（有性格的现代衬线），中文标题用 `Noto Serif SC`，营造社论/内参的权威感。
- **正文**：中文用 `Noto Sans SC`，保证长段中文阅读舒适；正文字号 16–17px，行高 1.75。
- **数据型标签**（cost_band / time_horizon / metrics 等）：用等宽字体 `JetBrains Mono` 或 `IBM Plex Mono`，做成小号大写 chip，制造「数据」质感。
- **禁止**把 Inter / Roboto / Arial / 系统默认无衬线当作主字体。

### 12.4 布局
- 单列阅读栏，`max-width: 760px`，水平居中，左右留白充足；窄屏自适应。
- 顶部 masthead：产品名用衬线大字 + 一句副标题（如「敢批判 · 会延展 · 能落地」），下方压一条 1px 发丝线。
- 输入区：一个大号 `textarea`，placeholder 像在「向分析师交办」，例：「描述你的想法或决策——我会拆开它的假设，给你两条可执行路径……」；配一个果断的提交按钮（深墨底 / 纸色字，hover 微动）。
- 结果区：按 12.6 信息架构分区呈现。**两条路径用左右两栏对照**，窄屏自动堆叠；conventional 与 unconventional 视觉上要一眼可辨（标签色 / 序号区分）。

### 12.5 加载状态（体验重点，务必做好）
模型要等 8–20 秒，**不能只放个转圈**：
- 提交后输入区收起，出现克制的「思考中」状态。
- 循环显示一组拟人化状态句（每约 2.5s 切换，淡入淡出），呼应分析师人格，例如：
  「正在拆解你的假设……」→「正在寻找最强的反对意见……」→「正在生成常规与非常规两条路径……」→「正在核验可执行性……」
- 配细线进度脉冲或光标闪烁等克制动效，不要花哨。

### 12.6 结果信息架构（与第 6 节一致）
依次呈现，每区块带一个小号大写英文 + 中文的栏目标签（如 `01 / 真实意图`）：
1. **真实意图**：`inferred_goal` + `really_optimizing_for`，作为开篇判断句，可用稍大的衬线引文样式。
2. **批判**：`advantages` 与 `disadvantages` 分两组；`disadvantages` / `hidden_risks` 用 `--accent` 红标记（如左侧一道红竖线）；`strongest_objection` 单独提为一句「最强反对意见」引文。
3. **换个角度**：`alternative_framing` + `counterfactuals`，用 `--accent-2` 绿系标记，与批判区形成冷暖对照。
4. **两条路径**：左右对照两栏。每栏含标签（常规 / 非常规）、`steps`，`cost_band` / `time_horizon` 做成等宽 chip，`why_it_might_work` / `why_it_might_fail` 用对比小标题。
5. **我的建议（verdict）**：整份内参的高潮，用 `--surface` 或带细边框的高亮区块、金色点睛标记；含 `decision`、`next_7_days`、`next_30_days`、`metrics`；`kill_criteria` 用红色强调，像「熔断条件」。
6. **不确定的地方**：`uncertain_points`，低饱和、小字，放在末尾——诚实但不喧宾夺主。

### 12.7 动效与细节
- 载入时各区块用 `animation-delay` 做轻微的错峰淡入上移（staggered reveal），一次性、克制即可。
- 发丝线、栏目标签的小号大写字距（`letter-spacing`）、纸张底叠一层极淡 noise / grain 纹理，增加质感。
- 按钮、chip、链接都要有清晰的 hover / focus 态；focus 必须可见以保证可访问性。
- 正文与纸张底的对比度要足够，保证可读性。

### 12.8 实现约束
- 纯原生 HTML / CSS / JS，无构建、无打包；JS 用 `fetch('/analyze')` 调后端，渲染返回的 DecisionContract。
- 全部颜色走 CSS 变量；不要在各处散写颜色。
- 单个 `style.css`，结构清晰；`app.js` 只负责三件事：提交请求、加载状态轮播、结果渲染。
- 整页在手机窄屏（≤480px）下可正常阅读：两栏路径堆叠、字号适配、点击区域足够大。
