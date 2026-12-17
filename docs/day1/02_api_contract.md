\# 校园社群推荐与内容审核平台——接口文档（v0.9）



> 日期：2026-12-17  

> 状态：草案，待两人互审后冻结为 v1.0  

> 作者：\_\_\_\_\_\_　互审：\_\_\_\_\_\_



\## 1. 通用约定



\- 服务地址：`http://127.0.0.1:8000`，无数据库，数据来自 `data/\*.csv`，缓存和审核记录保存在进程内存中。

\- 请求和响应使用 JSON、UTF-8；CSV 使用 UTF-8、逗号分隔、首行为表头。

\- ID：`user\_id` 形如 `u0001`，`item\_id` 形如 `i0001`，大小写敏感。

\- 审核标签枚举：`normal | ad | abuse | privacy`。

\- 推荐分数 `score` 只表示排序分，不解释为概率。

\- 错误响应统一为 `{"detail": "说明"}`；状态码使用 400、404、422、500。

\- 默认参数：`k=10`，`limit=20`；建议约束为 `1<=k<=50`、`1<=limit<=100`。

\- 当前没有会话 token；`/api/login` 只做用户存在性校验，不建立登录态。



\## 2. HTTP API 总表



| 方法与路径 | 入参 | 成功响应 | 主要错误 |

|---|---|---|---|

| `POST /api/login` | JSON `{"user\_id":"u0001"}` | 用户信息 | 404 用户不存在 |

| `POST /api/publish` | JSON `{"text":"待审核文本"}` | 审核结果 + 是否发布 | 400 文本不足 4 字；422 请求格式错误 |

| `GET /api/recommend` | 查询参数 `user\_id`（必填）、`k`（默认 10） | 推荐列表 | 404 用户不存在；422 参数缺失 |

| `GET /api/audit` | 查询参数 `limit`（默认 20） | 审核记录列表 | 422 参数类型错误 |

| `GET /api/stats` | 无 | 运行统计 | 无 |



\### 2.1 AuditResult



| 字段 | 类型 | 约束 | 说明 |

|---|---|---|---|

| `label` | string | 四类枚举之一 | 审核标签 |

| `confidence` | number | 0–1 | 模型置信度，不保证已校准 |

| `evidence` | string | 必须是 `text` 的连续子串 | `normal` 可为空；非 `normal` 应包含触发标签的关键证据 |

| `retry\_count` | integer | ≥0 | 目标字段：解析或调用失败后的重试次数 |

| `degraded` | boolean | true/false | 目标字段：是否使用离线降级结果 |



当前代码只返回前三个字段；`retry\_count`、`degraded` 是 v1.0 前需要补齐的接口目标。



\### 2.2 Recommendation



| 字段 | 类型 | 约束 |

|---|---|---|

| `item\_id` | string | 必须存在于内容表 |

| `title` | string | 内容标题 |

| `category` | string | 内容分类 |

| `score` | number | 离线排序分，越大越靠前 |

| `reason` | string | 面向用户的推荐理由，应能回指真实分类或行为依据，不得编造 |



推荐列表按 `score` 从高到低排序，最多 `k` 条；候选必须排除该用户已交互内容，即 `R\[user, item] == 0`。



\### 2.3 请求和响应示例



```json

POST /api/publish

{"text":"资料免费领，加微信"}

```



```json

{

&#x20; "audit": {

&#x20;   "label": "ad",

&#x20;   "confidence": 0.62,

&#x20;   "evidence": "资料免费领，加微信"

&#x20; },

&#x20; "published": false

}

```



```json

GET /api/recommend?user\_id=u0001\&k=10

\[

&#x20; {

&#x20;   "item\_id": "i0001",

&#x20;   "title": "内容1",

&#x20;   "category": "课程资料",

&#x20;   "score": 0.8123,

&#x20;   "reason": "因为你关注《课程资料》方向，所以为你推荐。"

&#x20; }

]

```



`published` 当前只表示“审核通过”；当前实现没有把新内容写回内容表或推荐矩阵，是否要求真正入库并立刻进入推荐池，见待冻结事项。



\## 3. 数据与模块边界



\### 3.1 数据文件



| 数据 | 文件 | 关键字段 | 备注 |

|---|---|---|---|

| 用户 | `users.csv` | `user\_id, age, dept, device, group\_id, signup\_day` | 320 个用户 |

| 内容 | `items.csv` | `item\_id, title, category, owner\_id, created\_ts` | 60 条内容 |

| D1 交互 | `interactions.csv` | `user\_id, item\_id, ts, hour, device, action, dwell\_sec, is\_noise` | 5290 条，含 5% 误点噪声 |

| D2 文本 | `texts.csv` | `text\_id, text, label, label\_source` | 900 条，四类标签，`groupB` 为第二标注组 |

| D3 社交 | `social.csv` | `src, dst, weight` | 971 条带权边，按无向关系使用 |

| D4 情境 | `context.csv` | `user\_id, item\_id, hour, device, is\_weekend` | 当前已加载，但基线算法未使用；`is\_weekend` 实际按 `hour>=18` 生成，字段名与语义需确认 |



数据默认由固定种子生成，不得替换为公开数据集或手工伪造。详细字段统计和标注一致性放到后续《数据说明书》。



\### 3.2 核心模块接口



| 模块 | 对内接口约定 |

|---|---|

| 数据层 | `load\_all(data\_dir) -> dict`；`build\_matrix(inter, n\_users, n\_items) -> ndarray(float32)`；`train\_test\_split(rows, ratio, seed) -> train, test`；`build\_text\_matrix(texts) -> X, y, vocab, labels`（字符级词袋）；`social\_edges(social, n\_users) -> \[(u,v,w), ...]` |

| 有监督算法 | 所有模型统一提供 `fit(X, y) -> self` 与 `predict(X) -> ndarray`，供网格实验调用 |

| 聚类 | `kmeans(X, k, seed=42, iters=100) -> labels, C, inertia`；`choose\_k(X, ks, seed=42) -> \[(k, silhouette, inertia)]` |

| 推荐 | 所有推荐器统一提供 `fit(R\[, W]) -> self` 与 `score(R) -> ndarray`；指标接口返回 P@K、R@K、冷启动 P@10 和冷启动用户数 |

| 大模型层 | `LLMClient.moderate(text) -> AuditResult`；`LLMClient.explain(user\_id, item\_title, reason) -> str`；支持切换后端和失败降级 |

| 实验入口 | `scripts/gen\_data.py` 生成数据；`ml/train.py --all/--supervised/--cluster/--recommend/--llm` 生成 `reports/\*.json` 和 `reports/\*.md` |

| 应用层 | 启动时加载 CSV、构建交互矩阵，初始化 `ItemKNN(topk=30)` 和 `LLMClient`；对外提供上节 5 个 HTTP 接口 |



\## 4. 大模型后端约定



通过环境变量配置：



```text

LLM\_BACKEND = mock | local | ollama | dashscope | deepseek | zhipu

LLM\_BASE\_URL

LLM\_MODEL

LLM\_API\_KEY

```



\- 默认后端是 `mock`，页面顶部显示的 `Qwen2.5-7B-Instruct` 只是模型配置名，不代表真实调用。

\- 当前 `chat` 遇到网络异常会静默回退到 mock；`moderate` 解析失败会直接返回 `normal / 0.0 / 空证据`，没有重试，也没有降级标记。

\- v1.0 目标：调用或解析失败后先重试；仍失败则降级，并在结果中返回 `retry\_count` 和 `degraded`，不能让解析失败在没有任何标记的情况下自动变成 `normal` 并发布。



\## 5. 待冻结事项



1\. `AuditResult` 是否正式加入 `retry\_count`、`degraded` 两个目标字段。

2\. `published=true` 是否必须意味着新内容真正入库并进入推荐池，以及是否应返回新 `item\_id`。

3\. `degraded=true` 的审核结果是否允许自动发布。

4\. 最终交付是四个独立页面，还是当前单页中的四个功能区。

5\. 推荐 `reason` 是否需要独立的依据字段；当前只有一句文本理由。

6\. D4 的 `is\_weekend` 是否改名，以及是否在后续实验中真正使用 D4。



\## 6. 版本记录



| 版本 | 日期 | 说明 |

|---|---|---|

| v0.9 | 2026-12-17 | 初稿：记录 5 个 HTTP 接口、核心数据结构、模块边界和待确认项 |

