"""校园社群大模型推荐与审核平台后端。

启动: python app/main.py  ->  http://127.0.0.1:8000
页面: 登录 / 发布 / 推荐流 / 审核反馈
"""
import json
import os
import sys
import time

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "ml"))
sys.path.insert(0, os.path.dirname(__file__))

import data as D  # noqa: E402
import llm_client  # noqa: E402
import recommend as RC  # noqa: E402

BASE = os.path.join(os.path.dirname(__file__), "..")
DATA = D.load_all(os.path.join(BASE, "data"))
N_U, N_I = len(DATA["users"]), len(DATA["items"])
R = D.build_matrix(DATA["inter"], N_U, N_I)
W = np.zeros((N_U, N_U), dtype=np.float32)
for a, b, w in D.social_edges(DATA["social"], N_U):
    W[a, b] = W[b, a] = w

app = FastAPI(title="Campus Rec & Moderation")
app.mount("/static", StaticFiles(directory=os.path.join(BASE, "app", "static")), name="static")
ENGINE = {
    "rec": None,
    "llm": llm_client.LLMClient(),
    "cache": {},
    "score_matrix": None,
    "audit": [],
}


@app.on_event("startup")
def _warm():
    t0 = time.time()
    ENGINE["rec"] = RC.ItemKNN(topk=30).fit(R)
    ENGINE["warm_sec"] = round(time.time() - t0, 2)
    ENGINE["score_matrix"] = ENGINE["rec"].score(R)

def _get_scores():
    if ENGINE["score_matrix"] is None:
        ENGINE["score_matrix"] = ENGINE["rec"].score(R)
    return ENGINE["score_matrix"]


@app.get("/", response_class=HTMLResponse)
def index():
    with open(os.path.join(BASE, "app", "static", "index.html"), encoding="utf-8") as f:
        return f.read()


@app.post("/api/login")
def login(body: dict):
    uid = body.get("user_id", "")
    if uid not in {u["user_id"] for u in DATA["users"]}:
        raise HTTPException(404, "user not found")
    return {"user_id": uid, "name": f"用户{uid[1:]}"}


@app.post("/api/publish")
def publish(body: dict):
    """发布内容: 先过审核, 通过后才进入推荐池。"""
    text = (body.get("text") or "").strip()
    if len(text) < 4:
        raise HTTPException(400, "text too short")
    res = ENGINE["llm"].moderate(text)
    ENGINE["audit"].append({"text": text, **res})
    published = res["label"] == "normal" and not res.get("degraded", False)
    return {"audit": res, "published": published}


@app.get("/api/recommend")
def recommend(user_id: str, k: int = 10):
    """给指定用户返回 Top-K 推荐, 并附可核验的理由。"""
    if user_id not in {u["user_id"] for u in DATA["users"]}:
        raise HTTPException(404, "user not found")
    ck = f"{user_id}:{k}"
    if ck in ENGINE["cache"]:
        return JSONResponse(ENGINE["cache"][ck])

    i = int(user_id[1:]) - 1
    seen = np.where(R[i] > 0)[0]

    if len(seen) == 0:
        scores = R.sum(axis=0).astype(float)
    else:
        scores = _get_scores()[i]

    cand = [j for j in np.argsort(scores)[::-1] if R[i, j] == 0][:k]
    items = {it["item_id"]: it for it in DATA["items"]}
    out = []

    for j in cand:
        it = items[f"i{j + 1:04d}"]

        if len(seen) == 0:
            pop = int(R[:, j].sum())
            basis = f"热门内容：已有 {pop} 次互动"
            proof = [str(pop)]
        else:
            same_cat = [
                m for m in seen
                if items[f"i{m + 1:04d}"]["category"] == it["category"]
            ]
            if same_cat:
                basis = f"《{it['category']}》方向：你已浏览 {len(same_cat)} 条同分类内容"
                proof = [it["category"], str(len(same_cat))]
            else:
                sims = ENGINE["rec"].S_[j, seen]
                pos = int(np.argmax(sims))
                source = items[f"i{seen[pos] + 1:04d}"]
                sim = float(sims[pos])
                basis = f"你浏览过的《{source['title']}》与该内容相似（相似度 {sim:.2f}）"
                proof = [source["title"]]

        explained = ENGINE["llm"].explain(user_id, it["title"], basis)
        if all(p in explained for p in proof):
            reason = explained
        else:
            reason = basis

        out.append({
            "item_id": it["item_id"],
            "title": it["title"],
            "category": it["category"],
            "score": round(float(scores[j]), 4),
            "reason": reason,
        })

    ENGINE["cache"][ck] = out
    return JSONResponse(out)

@app.get("/api/recommend_batch")
def recommend_batch(user_ids: str, k: int = 10):
    """一次请求返回多个用户的推荐，复用进程内的分数缓存。"""
    ids = [x.strip() for x in user_ids.split(",") if x.strip()]
    if not ids:
        raise HTTPException(400, "no user ids")
    if len(ids) > 50:
        raise HTTPException(400, "too many users")

    valid = {u["user_id"] for u in DATA["users"]}
    for uid in ids:
        if uid not in valid:
            raise HTTPException(404, f"user not found: {uid}")

    results = {}
    for uid in ids:
        results[uid] = json.loads(recommend(uid, k).body)
    return results


@app.get("/api/audit")
def audit(limit: int = 20):
    return ENGINE["audit"][-limit:]


@app.get("/api/stats")
def stats():
    return {"users": N_U, "items": N_I, "interactions": len(DATA["inter"]),
            "llm_backend": ENGINE["llm"].backend, "llm_model": ENGINE["llm"].model,
            "warm_sec": ENGINE.get("warm_sec"), "cache_size": len(ENGINE["cache"])}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)