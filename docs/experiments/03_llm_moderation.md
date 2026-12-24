# 第 3 项：大模型审核模块改造

> 日期：2026-12-25  
> 对应代码：`ml/llm_client.py`、`app/main.py`  
> 测试脚本：`scripts/test_llm_fallback.py`

## 1. 改造前基线

默认 `mock` 后端下，审核模块的基线结果是：

| 指标 | 改造前 |
|---|---:|
| Accuracy | 0.825 |
| Macro-F1 | 0.8091 |
| 证据非空且出现在原文 | 96/200 |
| 重试次数/降级字段 | 无 |

原实现的问题：

1. `extract_evidence` 对所有非 `normal` 标签都固定返回 `text[:12]`，不是真正抽取证据；
2. 网络失败时 `chat` 静默回退到 mock，调用方无法知道发生了降级；
3. JSON 解析失败时，`moderate` 直接返回 `label=normal`，没有重试；
4. 审核结果没有 `retry_count`、`degraded` 字段；
5. `publish` 只检查 `label == "normal"`，降级结果也可能被发布。

## 2. 改造内容

### 2.1 证据抽取

按标签建立关键词集合：

```text
ad:      微信、代写、刷单、返利、代理、免费领、答案、私聊、出售、包过
abuse:   脑子、笑死、滚、丢人、没上过学、配
privacy: 身份证、手机号、住址、钥匙
```

先在原文中查找关键词，再截取关键词前后各 12 个字符。这样证据片段一定是原文的连续子串，并且包含触发该标签的关键词。

### 2.2 结构化输出

`moderate` 现在至少返回以下 5 个字段：

```text
label        审核标签
confidence   0-1 的置信度
evidence     原文证据片段
retry_count  首次调用之后实际发生的重试次数
degraded     是否使用了离线降级结果
```

### 2.3 重试与降级

- 调用外部模型或解码 JSON 失败时，按 `LLM_MAX_RETRIES` 重试，默认重试 1 次；
- 只有全部尝试都失败，才使用 mock 规则降级；
- 正常成功：`degraded=false`，`retry_count` 为实际重试次数；
- 降级：`degraded=true`，`retry_count` 为最大重试次数；
- 解析失败不再直接变成 `normal`。

### 2.4 发布保护

`app/main.py` 中发布条件由：

```python
published = res["label"] == "normal"
```

改为：

```python
published = res["label"] == "normal" and not res.get("degraded", False)
```

降级结果不得自动发布。

## 3. 验证结果

### 3.1 正常路径

默认 mock 后端的正常审核结果示例：

```text
{'label': 'ad', 'confidence': 0.62, 'evidence': '资料免费领，加微信', 'retry_count': 0, 'degraded': False}
```

召回 200 条文本时：

- 标签预测分布：`normal=104, abuse=42, ad=35, privacy=19`；
- `nonempty=96`：所有预测为非 normal 的 96 条都有证据；
- `in_text=96`：这 96 条证据全部是原文子串；
- 在长度大于 12 的文本中，`evidence == text[:12]` 的数量为 0。

长度不超过 12 的短文本会把完整文本作为证据，因此它可能与 `text[:12]` 相等；这不是“固定取前缀”的缺陷。

### 3.2 重试与降级测试

`scripts/test_llm_fallback.py` 模拟了三种情况：

1. 第一次返回坏 JSON、第二次正常：`retry_count=1`，`degraded=false`；
2. 连续返回坏 JSON：重试耗尽后降级，`retry_count=1`，`degraded=true`；
3. 网络调用抛异常：重试后降级，`degraded=true`。

实际输出：

```text
parse retry -> success: retry_count=1, degraded=False
parse always failed -> fallback: label=ad, degraded=True
network error -> fallback: label=privacy, degraded=True
all fallback tests passed
```

### 3.3 发布保护测试

直接调用 `publish` 函数的验证结果：

```text
normal:   published=True
degraded: published=False
```

即使降级结果的 `label` 是 `normal`，也不会自动发布。

## 4. 指标说明

改造后 Accuracy 仍为 0.825、Macro-F1 仍为 0.8091，因为本次改造没有修改分类标签规则，只修复了证据抽取、结构化输出、失败重试和发布保护。

原始 `evidence_in_text=96/200` 指标仍保留用于和任务书基线对照；它的分母包含 200 条文本，其中预测为 `normal` 的文本没有证据。更有意义的补充指标是：

- 预测为非 normal 的 96 条文本中，96/96 的非空证据均出现在原文；
- 长文本中固定取前 12 字的证据数量为 0。

## 5. 已知限制

- 默认后端仍是 mock，未在本次实验中调用真实外部模型；重试与降级路径通过模拟异常验证。
- 当前 mock 的规则分类仍沿用基线，没有为了提高 Accuracy 而人工增加规则。
- mock 的 `abuse` 规则包含“配”这个较宽泛的关键词，会把部分“我配了一把钥匙”的隐私文本误判为 `abuse`。该问题属于 mock 规则本身的局限，不影响本次证据抽取和重试改造的验证。

## 6. 复现命令

```powershell
.\.venv\Scripts\python.exe ml\train.py --llm
.\.venv\Scripts\python.exe scripts\test_llm_fallback.py
```

输出文件：`reports/llm.json`、`reports/llm.md`。