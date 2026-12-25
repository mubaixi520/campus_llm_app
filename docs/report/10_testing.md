# 9 测试与复现

## 9.1 运行环境

主要实验环境：

- Windows 11；
- Python 3.14.8；
- numpy 2.5.5；
- FastAPI、uvicorn；
- matplotlib 3.11.2；
- 默认 LLM 后端为 mock，未配置真实模型密钥。

项目依赖以 `requirements.txt` 为准。所有机器学习算法使用 numpy 实现，没有依赖 scikit-learn。

## 9.2 随机种子

| 位置 | 种子/参数 |
|---|---|
| 数据生成 | `scripts/gen_data.py` 默认 `--seed 20260101` |
| 文本训练/测试切分 | `seed=7`，测试比例 0.25 |
| 推荐按用户留出 | `seed=42`，留出比例 0.2 |
| K-Means | `seed=42` |
| MF / SocialMF | `seed=42`，16 维隐向量，40 轮 |
| 逻辑回归网格 | 7 个学习率 × 3 个 L2，共 21 组 |

## 9.3 复现命令

在项目根目录、激活 `.venv` 后运行：

```powershell
python scripts\gen_data.py
python ml\train.py --all
python scripts\plot_convergence.py
python scripts\bench_recommend.py before
python scripts\bench_recommend.py after_cache
python scripts\bench_recommend.py after
python scripts\test_llm_fallback.py
```

启动应用：

```powershell
python app\main.py
```

浏览器访问 `http://127.0.0.1:8000`。

## 9.4 数据复现检查

执行 `gen_data.py --seed 20260101` 后，本次核对结果为：

```text
users=320 items=60 social=971 interactions=5290 texts=900
```

其中：

- D1 的 `is_noise=1` 记录为 264 条；
- D2 的 `label_source=groupB` 记录为 76 条；
- D4 与 D1 行数均为 5290。

这些数字与仓库中 `data/` 下的 CSV 一致，说明在固定种子下数据生成可复现。

## 9.5 功能验证

### 9.5.1 推荐结果

- `u0020` 返回 10 条推荐，全部为未看内容；
- 推荐理由不再出现原始固定模板；
- `u0320` 没有历史交互时，返回 5 条热门推荐；
- 对 `u0001`（已看完全部内容）返回空列表，符合候选过滤规则；
- `GET /api/recommend_batch?user_ids=u0020,u0021&k=5` 正常返回两个用户各 5 条结果；
- 批量接口输入为空时返回 400，未知用户返回 404。

### 9.5.2 大模型审核

`test_llm_fallback.py` 通过了以下测试：

- 首次 JSON 解析失败、第二次成功时，重试生效并返回有效结果；
- 连续解析失败时，返回 mock 兜底结果并标记降级；
- 外部后端网络错误时，重试后降级；
- 降级结果不能通过发布保护。

另外，在 D2 前 200 条文本上，96 条预测为非 normal 的样本均能返回非空且属于原文的证据片段；对长文本检查，未再使用固定前 12 字。

### 9.5.3 发布保护

针对 `/api/publish` 检查：

- `label=normal` 且 `degraded=false` 时 `published=true`；
- `degraded=true` 时即使标签为 normal，`published=false`。

## 9.6 结果文件

| 文件 | 内容 |
|---|---|
| `reports/supervised.json` | 21 组逻辑回归及其他分类器结果 |
| `reports/cluster.json` | k=2,3,4,5,6,8 的轮廓系数和惯性值 |
| `reports/recommend.json` | 推荐算法 P@10、R@10、冷启动 P@10 |
| `reports/llm.json` | 审核 Accuracy、Macro-F1、证据统计 |
| `reports/logreg_convergence.json` | 逻辑回归损失历史 |
| `reports/kmeans_convergence.json` | K-Means 惯性历史 |
| `reports/performance_before.json` | 优化前 P95 |
| `reports/performance_after_cache.json` | 仅分数缓存 P95 |
| `reports/performance_after.json` | 缓存 + 批量接口 P95 |

## 9.7 尚未完成的验证

- 没有使用真实 Qwen/DeepSeek 等外部模型进行端到端测试，只验证了 mock 和模拟失败路径；
- 没有做真实 HTTP 并发、长时间稳定性测试；
- 没有完成浏览器端的完整点击回归测试和截图留档；
- 没有验证新发布内容进入推荐池后缓存如何失效，因为当前版本尚未实现发布内容持久化；
- D4 特征未做消融实验。