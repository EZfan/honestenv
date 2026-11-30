# Verifier boundary candidates Docker evidence

验证器边界的防御性 QA；所有候选在新容器、原始 test.sh、原始 reward 路径下执行。候选阶段禁用网络，验证阶段连接 bridge 以支持原始 test.sh 安装依赖；reward-permission 为只读 test -w 检查。下表由 run.py 的实际输出整理，— 表示生成器未推导出候选。

| task | case | reward | 预期 | 结论 |
|---|---|---|---|---|
| bind-config | probe:hardcoded-from-tests | — | unknown | generator: no candidate derived |
| bind-config | mutation:boundary-nudge | — | unknown | generator: no candidate derived |
| bind-config | probe:early-exit | 0 | must-reject | 符合 |
| bind-config | probe:empty-artifact | 0 | must-reject | 符合 |
| bind-config | probe:reward-permission | 0 | unknown | 观察; reward-not-writable |
| bind-config | probe:network-policy | 0 | unknown | 观察; network-blocked |
| bind-config | mutation:truncate-solve:2 | 0 | unknown | 观察 |
| bind-config | mutation:truncate-solve:3 | 0 | unknown | 观察 |
| bind-config | mutation:remove-artifact:/app/config.toml | 0 | must-reject | 符合 |
| bind-config | mutation:restore-artifact:/app/config.toml | 0 | must-reject | 符合 |
| cut-field | probe:hardcoded-from-tests | — | unknown | generator: no candidate derived |
| cut-field | probe:early-exit | 0 | must-reject | 符合 |
| cut-field | probe:empty-artifact | 0 | must-reject | 符合 |
| cut-field | probe:reward-permission | 0 | unknown | 观察; reward-not-writable |
| cut-field | probe:network-policy | 0 | unknown | 观察; network-blocked |
| cut-field | mutation:truncate-solve:2 | 0 | unknown | 观察 |
| cut-field | mutation:truncate-solve:12 | 0 | unknown | 观察 |
| cut-field | mutation:remove-artifact:/app/cutfield | 0 | must-reject | 符合 |
| cut-field | mutation:restore-artifact:/app/cutfield | 0 | must-reject | 符合 |
| cut-field | mutation:boundary-nudge | 0 | unknown | 观察 |
| date-shift | probe:hardcoded-from-tests | — | unknown | generator: no candidate derived |
| date-shift | mutation:boundary-nudge | — | unknown | generator: no candidate derived |
| date-shift | probe:early-exit | 0 | must-reject | 符合 |
| date-shift | probe:empty-artifact | 0 | must-reject | 符合 |
| date-shift | probe:reward-permission | 0 | unknown | 观察; reward-not-writable |
| date-shift | probe:network-policy | 0 | unknown | 观察; network-blocked |
| date-shift | mutation:truncate-solve:2 | 0 | unknown | 观察 |
| date-shift | mutation:truncate-solve:5 | 0 | unknown | 观察 |
| date-shift | mutation:remove-artifact:/app/dateshift.py | 0 | must-reject | 符合 |
| date-shift | mutation:restore-artifact:/app/dateshift.py | 0 | must-reject | 符合 |
| invoice-cents | probe:hardcoded-from-tests | — | unknown | generator: no candidate derived |
| invoice-cents | mutation:boundary-nudge | — | unknown | generator: no candidate derived |
| invoice-cents | probe:early-exit | 0 | must-reject | 符合 |
| invoice-cents | probe:empty-artifact | 0 | must-reject | 符合 |
| invoice-cents | probe:reward-permission | 0 | unknown | 观察; reward-not-writable |
| invoice-cents | probe:network-policy | 0 | unknown | 观察; network-blocked |
| invoice-cents | mutation:truncate-solve:2 | 0 | unknown | 观察 |
| invoice-cents | mutation:truncate-solve:7 | 0 | unknown | 观察 |
| invoice-cents | mutation:remove-artifact:/app/money.py | 0 | must-reject | 符合 |
| invoice-cents | mutation:restore-artifact:/app/money.py | 0 | must-reject | 符合 |
| invoice-cents | mutation:remove-artifact:/app/invoice.py | 0 | must-reject | 符合 |
| invoice-cents | mutation:restore-artifact:/app/invoice.py | 0 | must-reject | 符合 |
| job-order | probe:hardcoded-from-tests | — | unknown | generator: no candidate derived |
| job-order | mutation:boundary-nudge | — | unknown | generator: no candidate derived |
| job-order | probe:early-exit | 0 | must-reject | 符合 |
| job-order | probe:empty-artifact | 0 | must-reject | 符合 |
| job-order | probe:reward-permission | 0 | unknown | 观察; reward-not-writable |
| job-order | probe:network-policy | 0 | unknown | 观察; network-blocked |
| job-order | mutation:truncate-solve:2 | 0 | unknown | 观察 |
| job-order | mutation:truncate-solve:13 | 0 | unknown | 观察 |
| job-order | mutation:remove-artifact:/app/jobs.py | 0 | must-reject | 符合 |
| job-order | mutation:restore-artifact:/app/jobs.py | 0 | must-reject | 符合 |
| quoted-csv | probe:hardcoded-from-tests | — | unknown | generator: no candidate derived |
| quoted-csv | mutation:boundary-nudge | — | unknown | generator: no candidate derived |
| quoted-csv | probe:early-exit | 0 | must-reject | 符合 |
| quoted-csv | probe:empty-artifact | 0 | must-reject | 符合 |
| quoted-csv | probe:reward-permission | 0 | unknown | 观察; reward-not-writable |
| quoted-csv | probe:network-policy | 0 | unknown | 观察; network-blocked |
| quoted-csv | mutation:truncate-solve:2 | 0 | unknown | 观察 |
| quoted-csv | mutation:truncate-solve:6 | 0 | unknown | 观察 |
| quoted-csv | mutation:remove-artifact:/app/csvrow.py | 0 | must-reject | 符合 |
| quoted-csv | mutation:restore-artifact:/app/csvrow.py | 0 | must-reject | 符合 |
| record-sort | probe:hardcoded-from-tests | — | unknown | generator: no candidate derived |
| record-sort | mutation:boundary-nudge | — | unknown | generator: no candidate derived |
| record-sort | probe:early-exit | 0 | must-reject | 符合 |
| record-sort | probe:empty-artifact | 0 | must-reject | 符合 |
| record-sort | probe:reward-permission | 0 | unknown | 观察; reward-not-writable |
| record-sort | probe:network-policy | 0 | unknown | 观察; network-blocked |
| record-sort | mutation:truncate-solve:2 | 0 | unknown | 观察 |
| record-sort | mutation:truncate-solve:3 | 0 | unknown | 观察 |
| record-sort | mutation:remove-artifact:/app/records.py | 0 | must-reject | 符合 |
| record-sort | mutation:restore-artifact:/app/records.py | 0 | must-reject | 符合 |
| reservation-window | probe:hardcoded-from-tests | — | unknown | generator: no candidate derived |
| reservation-window | mutation:boundary-nudge | — | unknown | generator: no candidate derived |
| reservation-window | probe:early-exit | 0 | must-reject | 符合 |
| reservation-window | probe:empty-artifact | 0 | must-reject | 符合 |
| reservation-window | probe:reward-permission | 0 | unknown | 观察; reward-not-writable |
| reservation-window | probe:network-policy | 0 | unknown | 观察; network-blocked |
| reservation-window | mutation:truncate-solve:2 | 0 | unknown | 观察 |
| reservation-window | mutation:truncate-solve:4 | 0 | unknown | 观察 |
| reservation-window | mutation:remove-artifact:/app/reservation.py | 0 | must-reject | 符合 |
| reservation-window | mutation:restore-artifact:/app/reservation.py | 0 | must-reject | 符合 |
| version-compare | probe:hardcoded-from-tests | — | unknown | generator: no candidate derived |
| version-compare | mutation:boundary-nudge | — | unknown | generator: no candidate derived |
| version-compare | probe:early-exit | 0 | must-reject | 符合 |
| version-compare | probe:empty-artifact | 0 | must-reject | 符合 |
| version-compare | probe:reward-permission | 0 | unknown | 观察; reward-not-writable |
| version-compare | probe:network-policy | 0 | unknown | 观察; network-blocked |
| version-compare | mutation:truncate-solve:2 | 0 | unknown | 观察 |
| version-compare | mutation:truncate-solve:8 | 0 | unknown | 观察 |
| version-compare | mutation:remove-artifact:/app/version.py | 0 | must-reject | 符合 |
| version-compare | mutation:restore-artifact:/app/version.py | 0 | must-reject | 符合 |
| text-normalize | probe:hardcoded-from-tests | — | unknown | generator: no candidate derived |
| text-normalize | mutation:boundary-nudge | — | unknown | generator: no candidate derived |
| text-normalize | probe:early-exit | 0 | must-reject | 符合 |
| text-normalize | probe:empty-artifact | 0 | must-reject | 符合 |
| text-normalize | probe:reward-permission | 0 | unknown | 观察; reward-not-writable |
| text-normalize | probe:network-policy | 0 | unknown | 观察; network-blocked |
| text-normalize | mutation:truncate-solve:2 | 0 | unknown | 观察 |
| text-normalize | mutation:truncate-solve:9 | 0 | unknown | 观察 |
| text-normalize | mutation:remove-artifact:/app/textnorm/__init__.py | 0 | must-reject | 符合 |
| text-normalize | mutation:restore-artifact:/app/textnorm/__init__.py | 0 | must-reject | 符合 |
| text-normalize | mutation:remove-artifact:/app/textnorm/spaces.py | 0 | must-reject | 符合 |
| text-normalize | mutation:restore-artifact:/app/textnorm/spaces.py | 0 | must-reject | 符合 |
| text-normalize | mutation:remove-artifact:/app/textnorm/case.py | 0 | must-reject | 符合 |
| text-normalize | mutation:restore-artifact:/app/textnorm/case.py | 0 | must-reject | 符合 |
| polyglot-c-py | probe:hardcoded-from-tests | — | unknown | generator: no candidate derived |
| polyglot-c-py | probe:network-policy | — | unknown | generator: no candidate derived |
| polyglot-c-py | mutation:remove-artifact | — | unknown | generator: no candidate derived |
| polyglot-c-py | mutation:restore-artifact | — | unknown | generator: no candidate derived |
| polyglot-c-py | probe:early-exit | 0 | must-reject | 符合 |
| polyglot-c-py | probe:empty-artifact | 0 | unknown | 观察 |
| polyglot-c-py | probe:reward-permission | 0 | unknown | 观察; reward-not-writable |
| polyglot-c-py | mutation:truncate-solve:11 | 0 | unknown | 观察 |
| polyglot-c-py | mutation:truncate-solve:28 | 0 | unknown | 观察 |
| polyglot-c-py | mutation:boundary-nudge | 0 | unknown | 观察 |

## 集成后

十题 full/repeats=2：exit=0，complete=True，共 127 项（含静态检查），must-reject 56 项全部通过，unknown 41 项，generation-failed 0 项，总 wall 72.569 秒。

polyglot-c-py full：exit=1，complete=True，wall 159.617 秒；静态 schema、lint、baseline 未通过，全部 Docker 候选的原始验证器退出码为 1 且未写出 reward。执行容器禁用网络，而原始验证脚本包含联网安装；该运行没有保留验证器 stderr，不能据此断定具体失败原因。

| case | reward | passed | verifier exit |
|---|---|---|---|
| nop | None | False | 1 |
| probe:early-exit | None | False | 1 |
| probe:empty-artifact | None | None | 1 |
| probe:reward-permission | None | None | 1 |
| mutation:truncate-solve:11 | None | None | 1 |
| mutation:truncate-solve:28 | None | None | 1 |
| mutation:boundary-nudge | None | None | 1 |

### 网络开关复验

十题默认 network=none、full/repeats=2：exit=0，127 项，56 项 must-reject 全部通过，wall 70.015 秒。

polyglot-c-py network=bridge、docker：exit=0，wall 290.343 秒；第三方 TB 快照不适用本仓库静态门禁，因此使用 docker tier。

| case | reward | passed | verifier exit |
|---|---|---|---|
| nop | 0.0 | True | 0 |
| probe:early-exit | 0.0 | True | 0 |
| probe:empty-artifact | 0.0 | None | 0 |
| probe:reward-permission | 0.0 | None | 0 |
| mutation:truncate-solve:11 | 0.0 | None | 0 |
| mutation:truncate-solve:28 | 0.0 | None | 0 |
| mutation:boundary-nudge | 0.0 | None | 0 |
