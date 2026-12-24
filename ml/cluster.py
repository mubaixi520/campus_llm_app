"""K-Means 与轮廓系数, 用于用户分群与分群数选择。"""
import numpy as np


def kmeans(X, k, seed=42, iters=100, return_history=False):
    """标准 K-Means: 随机选点初始化 + 最近质心分配 + 质心更新。

    return_history=True 时额外返回每轮的 inertia，用于绘制收敛曲线。
    """
    rng = np.random.default_rng(seed)
    X = np.asarray(X, dtype=np.float64)
    n = len(X)
    C = X[rng.choice(n, k, replace=False)].copy()
    labels = np.zeros(n, dtype=int)
    history = []

    for _ in range(iters):
        d = ((X[:, None, :] - C[None, :, :]) ** 2).sum(axis=2)
        new = d.argmin(axis=1)

        new_C = C.copy()
        for j in range(k):
            mask = new == j
            if mask.any():
                new_C[j] = X[mask].mean(axis=0)

        inertia = float(((X - new_C[new]) ** 2).sum())
        history.append(inertia)

        if np.array_equal(new, labels):
            labels = new
            C = new_C
            break

        labels = new
        C = new_C

    inertia = float(((X - C[labels]) ** 2).sum())
    if return_history:
        return labels, C, inertia, history
    return labels, C, inertia


def silhouette(X, labels):
    """轮廓系数, 取值 [-1, 1], 越大表示簇内越紧、簇间越远。"""
    X = np.asarray(X, dtype=np.float64)
    n = len(X)
    if len(set(labels)) < 2:
        return 0.0
    D = np.sqrt(((X[:, None, :] - X[None, :, :]) ** 2).sum(axis=2))
    s = np.zeros(n)
    for i in range(n):
        same = labels == labels[i]
        same[i] = False
        if same.sum() == 0:
            s[i] = 0.0
            continue
        a = D[i, same].mean()
        b = min(D[i, labels == c].mean() for c in set(labels) if c != labels[i])
        s[i] = (b - a) / max(a, b) if max(a, b) > 0 else 0.0
    return float(s.mean())


def choose_k(X, ks=(2, 3, 4, 5, 6, 8), seed=42):
    """遍历候选 k, 返回 [(k, silhouette, inertia), ...]。"""
    return [(k, silhouette(X, kmeans(X, k, seed)[0]), kmeans(X, k, seed)[2])
            for k in ks]