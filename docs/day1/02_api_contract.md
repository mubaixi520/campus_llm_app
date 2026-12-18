# 校园社群推荐与内容审核平台——接口文档（v1.0）

> 日期：2026-12-18
> 状态：已冻结，mubaixi520 与 ATX780 共同确认
> 编写：mubaixi520　互审：ATX780

本文件冻结 HTTP 接口、核心数据结构、模块边界和失败语义。v1.0 是目标接口约定，尚未实现的代码差距统一记录在第 6 节。

## 1. 通用约定

- 服务地址：`http://127.0.0.1:8000`；无数据库，数据来自 `data/*.csv`，缓存与审核记录保存在进程内存中。
- 请求和响应使用 JSON、UTF-8；CSV 使用 UTF-8、逗号分隔、首行为表头。
- ID：`user_id` 形如 `u0001`，`item_id` 形如 `i0001`，大小写敏感。
- 审核标签枚举：`normal | ad | abuse | privacy`。
- 推荐分数 `score` 只表示排序分，不解释为概率。
- 错误响应统一为 `{"detail": "说明"}`；使用 400、404、422、500。
- 默认参数：`k=10`，`limit=20`；约束 `1<=k<=50`、`1<=limit<=100`。
- 当前没有登录会话或 token；`/api/login` 只检查用户是否存在。
- v1.0 冻结后，字段名、字段含义、枚举值和错误码不得静默修改；新增能力需升级版本并由两人确认。

## 2. HTTP API

| 方法与路径 | 入参 | 成功响应 | 主要错误 |
|---|---|---|---|
| `POST /api/login` | JSON `{"user_id":"u0001"}` | `{"user_id":"u0001","name":"用户0001"}` | 404 用户不存在 |
| `POST /api/publish` | JSON `{"text":"待审核文本"}` | `{"audit":AuditResult,"published":bool}` | 400 文本不足 4 字；422 请求格式错误 |
| `GET /api/recommend` | `user_id` 必填，`k` 默认 10 | 推荐列表 | 404 用户不存在；422 参数缺失 |
| `GET /api/audit` | `limit` 默认 20 | 审核记录列表 | 422 参数类型或范围错误 |
| `GET /api/stats` | 无 | 运行统计 | 无 |

### 2.1 AuditResult

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `label` | string | 四类枚举之一 | 审核标签 |
| `confidence` | number | 0–1 | 模型置信度，不保证已校准 |
| `evidence` | string | 必须是 `text` 的连续子串 | `normal` 可为空；非 `normal` 应包含触发标签的关键证据 |
| `retry_count` | integer | ≥0，默认 0 | 首次调用之后实际发生的重试次数 |
| `degraded` | boolean | true/false | 是否为网络失败或解析失败后的降级结果 |

v1.0 要求审核结果包含上述 5 个字段。当前代码只返回前 3 个字段，`retry_count`、`degraded` 必须在本项目改造时补齐。

### 2.2 Recommendation

| 字段 | 类型 | 约束 |
|---|---|---|
| `item_id` | string | 必须存在于内容表 |
| `title` | string | 内容标题 |
| `category` | string | 内容分类 |
| `score` | number | 排序分，越大越靠前 |
| `reason` | string | 面向用户的推荐理由，必须能回指真实分类或用户行为，不得编造 |

- 推荐列表按 `score` 从高到低排序，最多 `k` 条。
- 候选必须排除该用户已交互内容，即 `R[user, item] == 0`。
- v1.0 不增加单独的 `reason_basis` 字段，但理由内容必须可核验。

### 2.3 请求与响应示例

```json
POST /api/publish
{"text":"资料免费领，加微信"}
```

```json
{
  "audit": {
    "label": "ad",
    "confidence": 0.62,
    "evidence": "资料免费领，加微信",
    "retry_count": 0,
    "degraded": false
  },
  "published": false
}
```

```json
GET /api/recommend?user_id=u0001&k=10
[
  {
    "item_id": "i0001",
    "title": "内容1",
    "category": "课程资料",
    "score": 0.8123,
    "reason": "因为你关注《课程资料》方向，所以为你推荐。"
  }
]
```

`published=true` 的冻结语义：仅在 `label == "normal"` 且 `degraded == false` 时为 true。它表示审核通过并可显示为已通过，**不表示新内容已经写入内容表或推荐矩阵**；该已知差距见问题清单 I-02。

## 3. 数据与模块边界

### 3.1 数据文件

| 数据 | 文件 | 关键字段 | 备注 |
|---|---|---|---|
| 用户 | `users.csv` | `user_id, age, dept, device, group_id, signup_day` | 320 个用户 |
| 内容 | `items.csv` | `item_id, title, category, owner_id, created_ts` | 60 条内容 |
| D1 交互 | `interactions.csv` | `user_id, item_id, ts, hour, device, action, dwell_sec, is_noise` | 5290 条，含 5% 误点噪声 |
| D2 文本 | `texts.csv` | `text_id, text, label, label_source` | 900 条，四类标签，`groupB` 为第二标注组 |
| D3 社交 | `social.csv` | `src, dst, weight` | 971 条带权边，按无向关系使用 |
| D4 情境 | `context.csv` | `user_id, item_id, hour, device, is_weekend` | 当前已加载但基线算法未使用；字段命名与语义留到数据说明书确认 |

数据由 `scripts/gen_data.py` 使用固定种子生成，禁止替换为公开数据集。详细统计和标注一致性放到后续《数据说明书》。

### 3.2 核心模块接口

| 模块 | 接口约定 |
|---|---|
| 数据层 | `load_all(data_dir) -> dict`；`build_matrix(inter, n_users, n_items) -> ndarray(float32)`；`train_test_split(rows, ratio, seed) -> train, test`；`build_text_matrix(texts) -> X, y, vocab, labels`；`social_edges(social, n_users) -> [(u,v,w), ...]` |
| 有监督算法 | 统一提供 `fit(X, y) -> self` 与 `predict(X) -> ndarray` |
| 聚类 | `kmeans(X, k, seed=42, iters=100) -> labels, C, inertia`；`choose_k(X, ks, seed=42) -> [(k, silhouette, inertia)]` |
| 推荐 | 统一提供 `fit(R[, W]) -> self` 与 `score(R) -> ndarray`；指标接口返回 P@K、R@K、冷启动 P@10 和冷启动用户数 |
| 大模型层 | `LLMClient.moderate(text) -> AuditResult`；`LLMClient.explain(user_id, item_title, reason) -> str` |
| 实验入口 | `ml/train.py --all/--supervised/--cluster/--recommend/--llm` 生成 `reports/*.json` 和 `reports/*.md` |
| 应用层 | 启动时加载 CSV、构建交互矩阵，初始化 `ItemKNN(topk=30)` 和 `LLMClient`，对外提供上节 5 个接口 |

## 4. 大模型后端与失败语义

环境变量：

```text
LLM_BACKEND = mock | local | ollama | dashscope | deepseek | zhipu
LLM_BASE_URL
LLM_MODEL
LLM_API_KEY
```

- 默认后端是 `mock`；页面显示的 `Qwen2.5-7B-Instruct` 只是模型配置名，不代表真实调用。
- 网络调用失败或模型 JSON 解析失败时必须先重试；仍失败才允许降级，并在结果中返回 `retry_count`、`degraded`。
- 解析失败不得在没有任何标记的情况下变成 `normal`。
- `degraded=true` 的审核结果不允许自动发布，即 `published` 必须为 false。
- 当前代码尚未实现重试、降级标记和上述发布限制，必须在后续 LLM 模块改造中补齐。

## 5. v1.0 冻结结论

1. `AuditResult` 增加 `retry_count`、`degraded` 两个字段。
2. `published=true` 仅表示审核通过，不承诺内容真正进入推荐池；真实入库作为后续扩展，记录在 I-02。
3. `degraded=true` 时不能自动发布。
4. 界面目标为四个独立页面：登录、发布、推荐流、审核记录；HTTP API 路径不变。
5. 推荐理由暂不新增独立字段，但必须能核验真实依据。
6. D4 的 `is_weekend` 命名和是否使用，留到第 3—5 天数据说明书阶段确认。

## 6. 已知代码差距

以下问题已在 `docs/day1/03_issue_log.md` 登记，v1.0 冻结不代表已经修复：

- 审核结果尚未返回 `retry_count`、`degraded`；
- 证据抽取固定为原文前 12 个字，尚未按触发词抽取；
- 推荐候选过滤条件仍为 `R[i,j] > 0`，与排除已交互内容的目标相反；
- `published=true` 时没有真正写入内容表；
- 页面仍是单页四区；
- D4 情境数据尚未进入算法；
- 默认 mock 后端的模型名展示需要进一步说明。

## 7. 版本记录

| 版本 | 日期 | 说明 |
|---|---|---|
| v0.9 | 2026-12-17 | 初稿：记录接口、数据边界与待冻结事项 |
| v1.0 | 2026-12-18 | 两人确认：加入重试与降级字段，明确发布、页面和理由约定 |