# 2 系统设计

## 2.1 总体架构

系统分为数据层、算法层、服务层和界面层：

```text
data/*.csv
    │
    ▼
ml/data.py ──► R 交互矩阵、W 社交矩阵、文本和用户特征
    │
    ├──► ml/supervised.py   文本分类
    ├──► ml/cluster.py      K-Means 聚类
    ├──► ml/recommend.py    ItemKNN / MF / SocialMF
    └──► ml/llm_client.py   审核与解释
              │
              ▼
        app/main.py（FastAPI）
         ├── 启动预热：加载数据、训练 ItemKNN、缓存分数矩阵
         ├── /api/recommend、/api/recommend_batch
         ├── /api/publish、/api/audit
         └── /api/login、/api/stats
              │
              ▼
       app/static/index.html（单页四区界面）
```

各模块职责：

| 模块 | 职责 |
|---|---|
| `ml/data.py` | 读取 CSV、构建用户—内容矩阵和社交矩阵 |
| `ml/supervised.py` | 逻辑回归、KNN、朴素贝叶斯和 CART |
| `ml/cluster.py` | K-Means、惯性值和轮廓系数 |
| `ml/recommend.py` | ItemKNN、MF、SocialMF |
| `ml/llm_client.py` | 审核、证据抽取、重试和离线降级 |
| `app/main.py` | 对外接口、缓存、状态管理和业务规则 |
| `app/static/index.html` | 登录、发布审核、推荐、审核反馈 |

## 2.2 启动与数据流

服务启动时依次完成以下工作：

1. 使用 `data.py` 读取 D1—D4；
2. 使用固定随机种子构建交互矩阵 `R` 和社交矩阵 `W`；
3. 训练 ItemKNN 推荐模型；
4. 计算并缓存 320×60 推荐分数矩阵；
5. 记录启动耗时，等待请求。

单次推荐请求的流程是：

```text
user_id → 检查用户 → 检查响应缓存
                         ├─ 命中：直接返回
                         └─ 未命中：取缓存分数矩阵中的该用户分数
                                  → 排除已看内容 → 生成推荐理由
                                  → 写入响应缓存 → 返回
```

发布请求的流程是：

```text
文本 → 长度检查 → LLM 审核（解析失败会重试）
     → 结构化 AuditResult → 写入审核记录
     → 仅当 label=normal 且 degraded=false 时 published=true
```

## 2.3 接口设计

代码最终实现以下端点：

| 方法 | 路径 | 参数 | 返回 |
|---|---|---|---|
| POST | `/api/login` | JSON：`user_id` | 用户编号、显示名称 |
| POST | `/api/publish` | JSON：`text` | `audit` 和 `published` |
| GET | `/api/recommend` | `user_id`、`k` | 推荐列表 |
| GET | `/api/recommend_batch` | `user_ids` 逗号分隔、`k` | `{用户编号: 推荐列表}` |
| GET | `/api/audit` | `limit` | 最近审核记录 |
| GET | `/api/stats` | 无 | 用户数、内容数、交互数、审核数、预热耗时 |

推荐结果的对象结构：

```json
{
  "item_id": "i0042",
  "title": "内容041",
  "category": "社团活动",
  "score": 0.9312,
  "reason": "因为你关注《社团活动》方向：你已浏览 4 条同分类内容，所以为你推荐。"
}
```

批量接口限制单次 1—50 个用户；输入为空返回 400，存在未知用户返回 404。它与单用户接口共享同一个分数缓存和各用户的响应缓存。

`AuditResult` 的字段为：

```text
label、confidence、evidence、retry_count、degraded
```

其中 `published` 只表示审核通过，不表示内容已经写入推荐池；当前版本不会持久化新发布内容。`degraded=true` 的结果不允许自动发布。

## 2.4 异常处理与保护机制

- 登录和推荐接口对未知用户返回 404；
- 发布文本少于 4 个字符时返回 400；
- 外部大模型解析失败或网络错误时，先重试，仍失败则使用离线 mock 结果并标记 `degraded=true`；
- 推荐候选显式排除 `R[i, j] > 0` 的已看内容；
- 推荐响应按 `user_id:k` 缓存，分数矩阵按进程生命周期缓存；
- 审核记录目前只保存在内存中，重启后会清空。

## 2.5 界面设计

`index.html` 是单个页面，包含四个功能区域：

1. 登录；
2. 发布内容与审核结果；
3. 推荐流；
4. 审核反馈记录。

界面会显示推荐理由、审核标签、置信度和证据。系统没有拆成四个独立页面，仍是单页四区布局；这一限制在第 11 章中记录。

## 2.6 系统边界

- 不提供真实用户注册和权限认证；
- 不向推荐池写入新发布内容；
- 不依赖数据库；
- 默认使用离线 mock LLM，真实 OpenAI 兼容后端未配置密钥；
- D4 的特征没有参与训练，`is_weekend` 的生成语义仍待确认；
- 不实现选做功能。