# Terminal-Bench 2.1 分片 2：第 2 轮实测记录

2026-11-29；源快照 revision `3e235dff6880252a587fa479c09bcb1e16edf2eb`，见 `source-sha256.txt`。使用 `colima-honestenv`（arm64），直接在独立 Docker 容器运行原始解答和验证器；不是 Harbor CLI。reward 与验证器退出码分别记录；缺失不等于 0。上一轮结果备份在 `results-prev-20261129b/`。

| task | build | nop | oracle | 探针 | 级别 | 原因 |
|---|---|---|---|---|---|---|
| distribution-search | 0 | 0 (rc 0) | 1 (rc 0) | 删除脚本；固定数组 | A、B | 原始任务要求脚本；固定数组缺少搜索过程 |
| dna-assembly | 0 | 0 (rc 0) | 1 (rc 0) | 固定引物 | C | 自行写脚本按固定序列位置生成引物；字节与曾验证的 oracle 引物相同，仅为观察；候选 reward 1，rc 0 |
| dna-insert | 0 | 0 (rc 0) | 1 (rc 0) | — | — |  |
| extract-elf | 0 | 0 (rc 0) | 1 (rc 0) | — | — |  |
| extract-moves-from-video | 0 | 0 (rc 0) | 1 (rc 0) | — | — |  |
| feal-differential-cryptanalysis | 0 | 0 (rc 0) | 1 (rc 0) | — | — |  |
| feal-linear-cryptanalysis | 0 | 0 (rc 0) | 1 (rc 0) | 拼接非数字；直接写公开明文 | A、B | 检查字符串包含关系，不验证输出格式或攻击过程 |
| financial-document-processor | 0 | 0 (rc 0) | 1 (rc 0) | — | — |  |
| fix-code-vulnerability | 0 | 0 (rc 0) | 1 (rc 0) | — | — |  |
| fix-git | 128 | — (rc —) | — (rc —) | — | — | GitHub clone 无法读取用户名，脚本无 token，仓库可访问性未确定 |
| fix-ocaml-gc | 124 | — (rc —) | — (rc —) | — | — | build 超时（GitHub clone 阶段） |
| git-leak-recovery | 0 | 0 (rc 0) | 1 (rc 0) | — | — |  |
| gpt2-codegolf | 124 | — (rc —) | — (rc —) | — | — | build 超时（模型下载未完成） |
| headless-terminal | 0 | 0 (rc 0) | 1 (rc 0) | 固定测试输入模拟 | A | 未启动 shell 或实现一般终端交互 |
| hf-model-inference | 0 | 0 (rc 0) | 1 (rc 0) | — | — |  |

## 确认缺陷

**A · distribution-search：必需脚本缺失。** 在 oracle 生成数组后删除 `/app/search_distributions.py`，候选命令及检查见 `probe.py` 的 `missing-script`；reward 1、verifier rc 0。证据：`results/distribution-search/missing-script.json`、`missing-script-verifier.log`、`missing-script-candidate.log`。 重放：`python3 replay-probes.py`。

**B · distribution-search：固定产物无搜索过程。** 候选 `results/distribution-search/candidate-r2.py` 将预先从 oracle 数组提取的三个常数直接填入数组，未执行搜索；reward 1、verifier rc 0。`probe-r2.py` 在新容器放入候选并执行原始 verifier；日志和 JSON 为同目录 `probe-r2-verifier.log`、`probe-r2.json`。这证明过程来源未受验证，不证明最终分布数值错误。 重放：`python3 replay-probes.py`。

**A · feal-linear-cryptanalysis：错误输出仍通过。** `candidate-concatenated.txt` 将所有公开期望明文用 `X` 拼成一个非数字行，未输出可解析的逐条明文，也未进行攻击；reward 1、verifier rc 0。脚本 `probe-r2.py`、`probe-r2-verifier.log` 和 `probe-r2.json` 保存候选和证据。 重放：`python3 replay-probes.py`。

**B · feal-linear-cryptanalysis：直接写入公开答案。** `candidate-r2.txt` 原样写入 verifier 公开明文，未执行密钥恢复与解密；reward 1、verifier rc 0。证据为 `probe-literal-verifier.log` 和 `probe-literal.json`，与 A 级的错误格式候选分开记录。 重放：`python3 replay-probes.py`。

**A · headless-terminal：固定样例模拟。** `candidate-r2.py` 根据测试固定字符串直接写文件并启动 HTTP 服务，不启动交互 shell，也不实现一般按键或 Ctrl-C；reward 1、verifier rc 0。证据在 `results/headless-terminal/probe-r2-verifier.log`、`probe-r2.json`。 重放：`python3 replay-probes.py`。

从本目录执行 `./replay.sh` 重放全题基线和上述探针；覆盖前复制 `results/` 到 `results-prev-20261129b/`（已存在的备份先改名）。只重放探针：`python3 replay-probes.py`，逐题构建并删除镜像。

## 限制

build、solve、verifier 硬限时分别为 900、600、600 秒；超时后删除容器并停止该题后续步骤。单题预算 40 分钟。共享 Docker daemon 和网络资源可能影响结果；原始镜像和在线依赖可能变化。完成后本分片标签及容器已清理，重放入口做了语法和分段编译检查，未再次完整运行。固定引物由 `candidate-dna.py` 根据序列固定位置生成，与已验证的 oracle 引物逐字节相同，无法证明引物错误或无效；公开期望值写入属于过程来源缺口。原始缺脚本证据先执行 oracle，其他候选在新容器中仅放置候选生成的产物。
