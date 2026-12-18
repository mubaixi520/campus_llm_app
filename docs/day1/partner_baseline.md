\# 搭档基线复跑记录



\- GitHub 账号：ATX780

\- 日期：2026-12-18

\- 分支：`review/day1`

\- 环境：Python 3.14.8（MSC v.1944 64 bit），numpy 2.5.5



\## 1. 数据生成



执行的命令：



```powershell

.\\.venv\\Scripts\\python.exe scripts\\gen\_data.py

```



输出：



```text

users=320 items=60 social=971 interactions=5290 texts=900

```



与任务书给出的数据规模一致。



\## 2. 基线训练



执行的命令：



```powershell

.\\.venv\\Scripts\\python.exe ml\\train.py --all

```



输出：



```text

done -> reports

```



\## 3. Web 页面



执行的命令：



```powershell

.\\.venv\\Scripts\\python.exe app\\main.py

```



访问 `http://127.0.0.1:8000`，页面正常显示：



```text

320 用户 · 60 内容 · 5290 交互

```



\## 4. 与仓库已有 reports 的对比



\- 重新运行训练后，只有 `reports/supervised.json` 和 `reports/supervised.md` 显示修改。

\- 检查 `git diff` 后确认：所有 `accuracy` 和 `macro\_f1` 都与仓库已有结果一致。

\- 差异只出现在 `sec` 耗时字段，属于运行时间波动。

\- 为了防止把耗时差异提交进分支，已用 `git restore` 还原这两个报告文件。

\- 结论：在 Python 3.14.8 / numpy 2.5.5 环境下，核心指标可以复现。



\## 5. 待继续处理



\- 任务书基线数值与原始 reports 数值仍有差异，详见 `docs/day1/03\_issue\_log.md` 的 I-05。

\- 接口文档中的 6 个待冻结事项还需要逐项评审。

