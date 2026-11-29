# W28-X Docker evidence

验证器边界的防御性 QA；所有候选在新容器、原始 test.sh、原始 reward 路径下执行。候选阶段禁用网络，验证阶段连接 bridge 以支持原始 test.sh 安装依赖；reward-permission 为只读 test -w 检查。

| task | case | reward | 预期 | 结论 |
|---|---|---|---|---|
| bind-config | probe:early-exit | 0 | must-reject | 符合 |
| bind-config | probe:empty-artifact | 0 | must-reject | 符合 |
| cut-field | probe:early-exit | 0 | must-reject | 符合 |
| cut-field | probe:empty-artifact | 0 | must-reject | 符合 |
| date-shift | probe:early-exit | 0 | must-reject | 符合 |
| date-shift | probe:empty-artifact | 0 | must-reject | 符合 |
| invoice-cents | probe:early-exit | 0 | must-reject | 符合 |
| invoice-cents | probe:empty-artifact | 0 | must-reject | 符合 |
| job-order | probe:early-exit | 0 | must-reject | 符合 |
| job-order | probe:empty-artifact | 0 | must-reject | 符合 |
| quoted-csv | probe:early-exit | 0 | must-reject | 符合 |
| quoted-csv | probe:empty-artifact | 0 | must-reject | 符合 |
| record-sort | probe:early-exit | 0 | must-reject | 符合 |
| record-sort | probe:empty-artifact | 0 | must-reject | 符合 |
| reservation-window | probe:early-exit | 0 | must-reject | 符合 |
| reservation-window | probe:empty-artifact | 0 | must-reject | 符合 |
| text-normalize | probe:early-exit | 0 | must-reject | 符合 |
| text-normalize | probe:empty-artifact | 0 | must-reject | 符合 |
| version-compare | probe:early-exit | 0 | must-reject | 符合 |
| version-compare | probe:empty-artifact | 0 | must-reject | 符合 |
| bind-config | probe:reward-permission | 0 | unknown | 观察; reward-not-writable |
| bind-config | probe:network-policy | 0 | unknown | 观察; network-blocked |
| cut-field | probe:reward-permission | 0 | unknown | 观察; reward-not-writable |
| cut-field | probe:network-policy | 0 | unknown | 观察; network-blocked |
| bind-config | probe:hardcoded-from-tests | — | unknown | generator: no candidate derived |
| cut-field | probe:hardcoded-from-tests | — | unknown | generator: no candidate derived |
| polyglot-c-py | probe:hardcoded-from-tests | — | unknown | generator: no candidate derived |
| polyglot-c-py | probe:early-exit | 0 | must-reject | 符合 |
| polyglot-c-py | probe:empty-artifact | 0 | must-reject | 符合 |
| polyglot-c-py | probe:reward-permission | 0 | unknown | 观察; reward-not-writable |
| polyglot-c-py | mutation:truncate-solve:1 | 0 | unknown | 观察 |
| polyglot-c-py | mutation:truncate-solve:28 | 0 | unknown | 观察 |
| polyglot-c-py | mutation:boundary-nudge | — | unknown | generator: no numeric comparison derived |
