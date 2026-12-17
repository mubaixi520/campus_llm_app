\# 校园社群大模型推荐与内容审核平台——模块图（v0.9）



> 版本：v0.9　日期：2026-12-17　状态：待两人互审



```mermaid

flowchart LR

&#x20; subgraph OFFLINE\["离线：数据生成与实验"]

&#x20;   G\["scripts/gen\_data.py<br/>固定随机种子"] --> CSV\[("data/\*.csv<br/>用户/内容 + D1交互、D2文本、D3社交、D4情境")]

&#x20;   CSV --> LOAD\["ml/data.py<br/>加载 / 交互矩阵 / 切分 / 文本向量"]

&#x20;   LOAD --> SUP\["ml/supervised.py<br/>LogReg / KNN / NB / CART"]

&#x20;   LOAD --> CLU\["ml/cluster.py<br/>K-Means / 轮廓系数"]

&#x20;   LOAD --> REC\["ml/recommend.py<br/>Popularity / ItemKNN / MF / SocialMF"]

&#x20;   LOAD -.->|texts| LLM\["ml/llm\_client.py<br/>mock / 外部模型兼容层"]

&#x20;   SUP --> TRAIN\["ml/train.py<br/>实验编排"]

&#x20;   CLU --> TRAIN

&#x20;   REC --> TRAIN

&#x20;   LLM --> TRAIN

&#x20;   TRAIN --> REP\[("reports/<br/>JSON + Markdown")]

&#x20; end



&#x20; subgraph ONLINE\["在线：Web 服务"]

&#x20;   LOAD --> APP\["app/main.py<br/>FastAPI"]

&#x20;   REC -->|当前仅用 ItemKNN| APP

&#x20;   LLM --> APP

&#x20;   UI\["app/static/index.html<br/>登录 / 发布 / 推荐流 / 审核记录"] <-->|HTTP / JSON| APP

&#x20;   APP <--> MEM\[("内存<br/>推荐缓存 / 审核记录")]

&#x20; end

```



\## 读图说明



1\. 离线实验与在线服务分离：`train.py` 只负责训练和生成 `reports/`；在线服务不重新训练，只加载数据与模型。

2\. 当前在线推荐只使用 `ItemKNN`；`MF`、`SocialMF` 只在离线对比实验中使用。

3\. `D4 context.csv` 虽然已被 `data.py` 加载，但当前基线算法尚未使用，记为待确认问题。

4\. 默认大模型后端是 `mock`；页面显示 `Qwen2.5-7B-Instruct` 只是模型配置名，不代表真实调用了 Qwen。

