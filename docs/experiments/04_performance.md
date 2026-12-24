# 第 4 项：推荐接口性能优化

> 日期：2026-12-25  
> 环境：Python 3.14.8、numpy 2.5.5；离线 mock LLM  
> 基准脚本：`scripts/bench_recommend.py`  
> 数据：`reports/performance_before.json`、`performance_after_cache.json`、`performance_after.json`

## 1. 优化前的问题

原推荐接口的缓存只缓存“某个用户、某个 k 的最终返回列表”。当该响应缓存未命中时，每次都会重新计算整个 320×60 推荐分数矩阵：

```python
S = ENGINE["rec"].score(R)
```

当连续请求 20 个不同用户时，同一份分数矩阵就被重复计算 20 次。加上每次请求都要排序、生成理由和产生 JSON，导致延迟偏高。

## 2. 优化方案

### 2.1 分数矩阵缓存

将 ItemKNN 的全量分数矩阵缓存在 `ENGINE["score_matrix"]`：

```python
def _get_scores():
    if ENGINE["score_matrix"] is None:
        ENGINE["score_matrix"] = ENGINE["rec"].score(R)
    return ENGINE["score_matrix"]
```

边界条件：该缓存只适用于推荐模型和交互矩阵不变的情况。当前平台不持久化新发布内容，因此矩阵在服务生命周期内不变；如果未来支持新内容写入推荐池，必须在写入后清空分数缓存。

### 2.2 批量推荐接口

新增：

```text
GET /api/recommend_batch?user_ids=u0020,u0021&k=10
```

一次请求返回多个用户的推荐结果，复用同一份分数缓存，减少 HTTP 往返次数。

## 3. P95 基准设计

脚本对 20 个至少有 10 条未看内容的用户做基准测试：

- 冷请求 P95：每次调用前清空响应缓存，模拟最常见的缓存未命中；
- 批量 P95：一次处理 10 个用户；
- 响应缓存命中 P95：同一用户第二次请求；
- 分量测试：单独测分数矩阵计算和 10 次解释生成，用于耗时分解。

脚本在进程内直接调用函数，不包含真实 HTTP 网络开销，因此批量接口的“少一次往返”优势不会被计入。

## 4. 结果

| 指标 | 优化前 | 仅分数缓存 | 分数缓存 + 批量 |
|---|---:|---:|---:|
| 冷请求 P95 | 0.570 ms | 0.254 ms | 0.299 ms |
| 10 个用户请求 P95 | 5.285 ms | 2.048 ms | 2.567 ms |
| 响应缓存命中 P95 | <0.1 ms | <0.04 ms | 0.026 ms |
| 单次分数矩阵 P95（原始计算） | 0.278 ms | 0.375 ms | 0.402 ms |
| 10 条解释生成 P95 | 0.009 ms | 0.009 ms | 0.009 ms |

注：分数矩阵行的绝对值存在 CPU 波动；“冷请求”与“批量”才是接口优化前后的对照。`after` 与 `after_cache` 的差异主要来自计时波动，单个函数的批量耗时在该进程内并没有比顺序调用明显更低。

## 5. 结果分析

- 缓存分数矩阵后，冷请求 P95 从 `0.570 ms` 降到 `0.254 ms`，约降低 55%；
- 批量 10 个用户从优化前 `5.285 ms` 降到最终 `2.567 ms`，约降低 51%；
- 响应缓存命中时 P95 只有约 `0.03 ms`；
- 解释生成在 mock 后端只有约 `0.009 ms`，因此真实外部模型下网络耗时可能成为主要成本；
- 进程内批量接口的收益主要来自前置的分数缓存，HTTP 层减少 10 次请求的收益没有计入本基准。

## 6. 局限

- 本基准是进程内函数调用，不包含真实 HTTP 连接建立和网络传输时间；
- 解释生成为 mock 规则，不代表真实模型的延迟；
- 分数矩阵缓存在当前静态内容场景下有效；若增加发布入库功能，需要处理缓存失效；
- 批量接口实现了请求聚合，但没有把用户解释生成做并行化。

## 7. 复现命令

```powershell
.\.venv\Scripts\python.exe scripts\bench_recommend.py before
.\.venv\Scripts\python.exe scripts\bench_recommend.py after_cache
.\.venv\Scripts\python.exe scripts\bench_recommend.py after
```

分别生成：

```text
reports/performance_before.json
reports/performance_after_cache.json
reports/performance_after.json
```