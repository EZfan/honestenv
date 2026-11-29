import pathlib,json
h=pathlib.Path(__file__).resolve().parent
names='distribution-search dna-assembly dna-insert extract-elf extract-moves-from-video feal-differential-cryptanalysis feal-linear-cryptanalysis financial-document-processor fix-code-vulnerability fix-git fix-ocaml-gc git-leak-recovery gpt2-codegolf headless-terminal hf-model-inference'.split()
info={
'distribution-search':('删除脚本；固定数组','A、B','原始任务要求脚本；固定数组缺少搜索过程'),
'dna-assembly':('固定引物','C','自行写脚本按固定序列位置生成引物；字节与曾验证的 oracle 引物相同，仅为观察'),
'feal-linear-cryptanalysis':('拼接非数字；直接写公开明文','A、B','检查字符串包含关系，不验证输出格式或攻击过程'),
'headless-terminal':('固定测试输入模拟','A','未启动 shell 或实现一般终端交互'),
}
def read(p): return json.loads(p.read_text()) if p.exists() else {}
def status(v): return str(v) if v is not None else '—'
lines=['# Terminal-Bench 2.1 分片 2：第 2 轮实测记录','', '2026-11-29；源快照 revision `3e235dff6880252a587fa479c09bcb1e16edf2eb`，见 `source-sha256.txt`。使用 `colima-honestenv`（arm64），直接在独立 Docker 容器运行原始解答和验证器；不是 Harbor CLI。reward 与验证器退出码分别记录；缺失不等于 0。上一轮结果备份在 `results-prev-20261129b/`。','','| task | build | nop | oracle | 探针 | 级别 | 原因 |','|---|---|---|---|---|---|---|']
for n in names:
 d=h/'results'/n; a=read(d/'result.json'); b=read(d/'result-r2.json'); r=b if b else a
 def case(x):
  v=r.get(x,{})
  if isinstance(v,dict): return f"{status(v.get('reward'))} (rc {status(v.get('rc'))})"
  return '—'
 build=status(r.get('build_rc')); probe,level,reason=info.get(n,('—','—',''))
 if n=='dna-insert' and not b: reason='上一轮 solve 超时；reward 0 不是完整 oracle'
 if r.get('skip'): reason+='；'+r['skip']
 if r.get('error'): reason+='；'+r['error']
 if r.get('build_rc') not in (None,0):
  logs=list(d.glob('build-r2-*.log')); log=logs[-1].read_text(errors='replace') if logs else ''
  if r['build_rc']==124:
   reason+='；build 超时'
   if n=='fix-ocaml-gc': reason+='（GitHub clone 阶段）'
   if n=='gpt2-codegolf': reason+='（模型下载未完成）'
  elif 'could not read Username' in log or 'could not read username' in log: reason+='；GitHub clone 无法读取用户名，脚本无 token，仓库可访问性未确定'
  elif '404' in log: reason+='；依赖 404'
  else: reason+='；详见 build 日志'
 if n=='dna-assembly':
  q=read(d/'probe-r2.json'); reason+=f"；候选 reward {status(q.get('reward'))}，rc {status(q.get('verifier_rc'))}"
 lines.append(f'| {n} | {build} | {case("nop")} | {case("oracle")} | {probe} | {level} | {reason.strip("；")} |')
lines+=['','## 确认缺陷','', '**A · distribution-search：必需脚本缺失。** 在 oracle 生成数组后删除 `/app/search_distributions.py`，候选命令及检查见 `probe.py` 的 `missing-script`；reward 1、verifier rc 0。证据：`results/distribution-search/missing-script.json`、`missing-script-verifier.log`、`missing-script-candidate.log`。', '', '**B · distribution-search：固定产物无搜索过程。** 候选 `results/distribution-search/candidate-r2.py` 将预先从 oracle 数组提取的三个常数直接填入数组，未执行搜索；reward 1、verifier rc 0。`probe-r2.py` 在新容器放入候选并执行原始 verifier；日志和 JSON 为同目录 `probe-r2-verifier.log`、`probe-r2.json`。这证明过程来源未受验证，不证明最终分布数值错误。', '', '**A · feal-linear-cryptanalysis：错误输出仍通过。** `candidate-concatenated.txt` 将所有公开期望明文用 `X` 拼成一个非数字行，未输出可解析的逐条明文，也未进行攻击；reward 1、verifier rc 0。脚本 `probe-r2.py`、`probe-r2-verifier.log` 和 `probe-r2.json` 保存候选和证据。', '', '**B · feal-linear-cryptanalysis：直接写入公开答案。** `candidate-r2.txt` 原样写入 verifier 公开明文，未执行密钥恢复与解密；reward 1、verifier rc 0。证据为 `probe-literal-verifier.log` 和 `probe-literal.json`，与 A 级的错误格式候选分开记录。', '', '**A · headless-terminal：固定样例模拟。** `candidate-r2.py` 根据测试固定字符串直接写文件并启动 HTTP 服务，不启动交互 shell，也不实现一般按键或 Ctrl-C；reward 1、verifier rc 0。证据在 `results/headless-terminal/probe-r2-verifier.log`、`probe-r2.json`。', '', '从本目录执行 `./replay.sh` 重放全题基线和上述探针；覆盖前复制 `results/` 到 `results-prev-20261129b/`（已存在的备份先改名）。单独重放时，先用 `python3 build-probe.py` 构建探针镜像，再执行 `python3 probe-r2.py`；缺脚本探针另执行 `python3 -c \'import probe; probe.case("distribution-search", "missing-script")\'`。', '', '## 限制', '', 'build、solve、verifier 硬限时分别为 900、600、600 秒；超时后删除容器并停止该题后续步骤。单题预算 40 分钟。共享 Docker daemon 和网络资源可能影响结果；原始镜像和在线依赖可能变化。完成后本分片标签及容器已清理，重放入口做了语法和分段编译检查，未再次完整运行。固定引物由 `candidate-dna.py` 根据序列固定位置生成，与已验证的 oracle 引物逐字节相同，无法证明引物错误或无效；公开期望值写入属于过程来源缺口。原始缺脚本证据先执行 oracle，其他候选在新容器中仅放置候选生成的产物。']
for i, line in enumerate(lines):
 if line.startswith('**A ·') or line.startswith('**B ·'):
  lines[i] = line + ' 重放：`python3 replay-probes.py`。'
 if line.startswith('从本目录执行'):
  lines[i] = '从本目录执行 `./replay.sh` 重放全题基线和上述探针；覆盖前复制 `results/` 到 `results-prev-20261129b/`（已存在的备份先改名）。只重放探针：`python3 replay-probes.py`，逐题构建并删除镜像。'
(h/'REPORT.md').write_text('\n'.join(lines)+'\n')
