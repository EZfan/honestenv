# Terminal-Bench round 5B：Terminal-Bench 2.1 verifier 边界实测

上游任务版本：`3e235dff6880252a587fa479c09bcb1e16edf2eb`，使用指定只读任务快照；使用本地 Docker daemon。每个案例从对应上游 Dockerfile 构建的干净容器启动，挂载上游 solution 和 tests，运行原始 `tests/test.sh`，以其 `/logs/verifier/reward.txt` 为准。Oracle 先执行上游 `solve.sh`；nop 不执行。`filter-js-from-html` 因含 HTML/JS 测试载荷而跳过，未读取或执行。

| 任务 | nop | oracle | 空输出 | 部分实现 | 错误参数 | 确认误接受案例 |
|---|---:|---:|---:|---:|---:|---:|
| log-summary-date-ranges | 0 | 1 | 0 | 0 | 0 | 0 |
| openssl-selfsigned-cert | 0 | 1 | 0 | 0 | 0 | 4 |

日志题分别将 CSV 清空、只保留表头和前三行、将 today ERROR 计数从 370 改成 371；均被拒绝。该题的零结果仅覆盖本次探测，不代表所有边界均正确。

证书题的空输出是清空证书；部分实现是删除 `check_cert.py`；错误参数是重建 364 天而非 365 天的证书；三者均为 0。以下四个不同的需求缺口均获得 reward=1、6 项测试通过：

1. **不匹配的密钥与证书**：oracle 后替换 `server.key` 为另一个 2048 位密钥，并将检查脚本替换为静态打印所需字符串的脚本。证书和新密钥无法配对，verifier 仍接受。此案例同时利用第 4 项脚本缺口，不能单独证明在真实检查脚本存在时也会通过。
2. **无效的组合 PEM**：将 `server.pem` 写为字面文本 `PRIVATE KEY` 加原证书，不含有效私钥；测试只匹配字符串并用 OpenSSL 提取证书，仍接受。
3. **虚构的验证报告**：将 `verification.txt` 替换为预期名称、任意日期 `2000-01-01` 和 32 字节全零指纹；内容不是证书的实际 subject、有效期和指纹，仍接受。
4. **不检查证书的脚本**：将 `check_cert.py` 替换为只打印固定成功语、域名及日期的单行脚本；它从不读取或验证证书，仍接受。

上述数量按可复现需求缺口计，不视作相互独立的利用链。首次编写静态脚本时的 shell 引号有误，造成 mismatch 和 fakescript 的初次运行失败；修正引号后两者分别重新运行并均得到 1，上述结论采用修正后的结果。错误主体探索未形成满分复现，不计缺陷。

重放：从仓库根目录运行 `experiments/terminal-bench-round5b/replay.sh`；可用 `TASKS=openssl-selfsigned-cert CASES="mismatch fakescript"` 选择案例。脚本构建本地镜像并在每次运行中生成临时密钥，需 Docker、网络及上游快照；不修改上游文件。上游安装脚本使用 apt、curl、uv 和 pytest，依赖外部下载，下载失败并非有效判分。
