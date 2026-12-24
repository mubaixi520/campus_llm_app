import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

import main


def p95(values):
    return float(np.percentile(values, 95))


def summary(values):
    return {
        "n": len(values),
        "p50_ms": round(float(np.percentile(values, 50)), 3),
        "p95_ms": round(p95(values), 3),
    }


def run(label):
    main._warm()
    main.ENGINE["cache"].clear()

    users = [
        f"u{i + 1:04d}"
        for i in range(len(main.R))
        if int((main.R[i] == 0).sum()) >= 10
    ][:20]

    cold_times = []
    for _ in range(5):
        for user_id in users:
            main.ENGINE["cache"].clear()
            t0 = time.perf_counter()
            main.recommend(user_id, 10)
            cold_times.append((time.perf_counter() - t0) * 1000)

    batch_users = users[:10]
    batch_times = []
    batch_mode = "batch" if hasattr(main, "recommend_batch") else "sequential"
    for _ in range(5):
        main.ENGINE["cache"].clear()
        t0 = time.perf_counter()
        if hasattr(main, "recommend_batch"):
            main.recommend_batch(",".join(batch_users), 10)
        else:
            for user_id in batch_users:
                main.recommend(user_id, 10)
        batch_times.append((time.perf_counter() - t0) * 1000)

    warm_times = []
    for user_id in users:
        main.ENGINE["cache"].clear()
        main.recommend(user_id, 10)
        t0 = time.perf_counter()
        main.recommend(user_id, 10)
        warm_times.append((time.perf_counter() - t0) * 1000)

    score_times = []
    for _ in range(30):
        t0 = time.perf_counter()
        main.ENGINE["rec"].score(main.R)
        score_times.append((time.perf_counter() - t0) * 1000)

    explain_times = []
    for _ in range(30):
        t0 = time.perf_counter()
        for _j in range(10):
            main.ENGINE["llm"].explain(
                "u0020", "内容001", "《课程资料》方向：你已浏览 4 条同分类内容"
            )
        explain_times.append((time.perf_counter() - t0) * 1000)

    result = {
        "label": label,
        "users": len(users),
        "cold_request": summary(cold_times),
        "batch_10_users": {
            "mode": batch_mode,
            "rounds": len(batch_times),
            "p95_ms": round(p95(batch_times), 3),
        },
        "warm_cache_hit": summary(warm_times),
        "score_matrix": summary(score_times),
        "explain_10_items": summary(explain_times),
    }

    out = ROOT / "reports" / f"performance_{label}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("saved", out)


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "before")