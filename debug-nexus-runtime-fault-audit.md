# Debug Session: nexus-runtime-fault-audit

- Started: 2026-12-06
- Project root: `<repo>`
- Baseline: `main@c90e670`, dirty 0.4.0 working tree
- Audit branch: `audit/runtime-fault-20261206`
- Scope: real user-path dialogue, lifecycle interruption, clean Windows Sandbox development, context compression, screenshot/layout/media, ordinary correctness
- Evidence dir: `C:\Users\<user>\AppData\Local\Temp\nexus-runtime-fault-audit`
- Runtime log in each isolated `NEXUS_HOME`: `logs/runtime-events.jsonl`
- Frontend evidence: `logs/frontend-errors.jsonl`; native crash: `logs/faulthandler.log`
- Progress: complete for this pass; source and packaged self-tests 78/78; final hashes recorded in docs/04-开发日志.md

## Hypotheses and conclusions

| ID | Hypothesis | Evidence | Conclusion |
|---|---|---|---|
| H1 | Exit during an active Agent turn leaves stale state or unreadable history | Force kill PID 36840 while `stopHidden=false`; 73 messages remained decryptable; restart showed idle/send enabled and no automatic replay. Exact instruction-execution timing was not proven by complete tool-ID pairing. | PARTIALLY CONFIRMED: no corruption/stale running UI; interrupted tool result not finalized. No automatic turn resume by design. |
| H2 | Exit during computer use leaves VM/RDP or prevents recovery | After kill, VM/RDP/vmwp remained. Reopen computer page recovered run `20261206-170722-8755f3`, output report and HLS 2030×1102. `wsb stop` later removed VM/remote session. | REJECTED for tested recovery path; normal shutdown cleanup separately logged. |
| H3 | Compression failure/interruption loses current instruction or advances cursor incorrectly | Real request initially had two user messages for one stored user row. Empty handoff advanced cursor in probe. Fixes: current row excluded from summary and appended once; blank rejected; Cancelled propagated. Real 89,440→14,507, upto 288/current 289; subsequent answer retained EV-0000 and marker. Kill during slow summary: integrity ok, 101 rows, upto 0. | CONFIRMED and FIXED; regression in 78/78 self-test. |
| H4 | Screenshot/preview/video layout causes clipping/stretch/coordinate errors | Live video and fullscreen screenshots visually correct; 970×526 video rect vs 2030×1102 intrinsic, object-fit contain, aspectError=false. Region normalization passed negative/right overflow/reverse/min-size. Multi-monitor interactive drag, all preview formats and arbitrary DPI not exercised. | INCONCLUSIVE for uncovered cases; no defect in tested sandbox/fullscreen path. |
| H5 | Missing correlation diagnostics prevent reconstruction | Added run/session/tool/request IDs, lifecycle, compression, RPC, screenshot, frontend ring and exception hooks. Found and fixed `tool_output_read` adapter context bug. | CONFIRMED and FIXED; privacy fields reviewed. |

## Additional confirmed ordinary bug

`tool_output_read` was registered through a plugin `_RegistryAdapter` lacking `current_context()`, so real continuation returned `AttributeError`. Fixed via global `Registry.current_context()`, enforced current session and integer parameter errors. Real model used it and found `END-MARKER-9F2C` at line 502. Cross-session read denied.

## Verified clean-sandbox development

Packaged Nexus started Windows Sandbox with networking disabled and no host project/user/key mapping. The model created `tinycalc`, ran 11 passing unittest cases and CLI checks, and wrote `tinycalc-report.md`. This proves the guest development/execute/read-output path, not coverage of every Windows application or installer.

## Remaining risks / not claimed as tested

- Interactive multi-monitor region selection and physical-pixel correspondence; normalization only.
- Image attachment limit at actual provider API and very large text attachments; construction logic only.
- Compression during actual GUI process kill at the SQLite commit instant; child process kill while summary request was pending was tested.
- Third-party plugin readiness race: one `未知工具：echo_text`, immediately passed on rerun; needs repeated stress.
- Native `window.confirm` blocks CDP JS evaluation; observed and clarified, not changed to custom modal.
- Guest CLI Chinese error/usage text was mojibake in captured output; encoding fix pending prioritization.
- First WebView2 startup produced a pywebview `_returnValuesCallbacks.get_state... is not a function` thread exception once; not reproduced after restart, needs reload/race stress.
- No git commit was created. 0.3.0 tag/release and online services were not modified.

## Artifacts

- MCP: `<repo>\tools\nexus_audit_mcp.py`, 11 tools; stdio handshake verified.
- Screenshots: `evidence/chat-active.png`, `sandbox-recovered.png`, `sandbox-live.png`, `sandbox-fullscreen.png`, `after-exit-fullscreen-os.png`, `renderer-blocked.png`.
- Probes: `context_fault_probe.py`, `ordinary_probe.py`, `compress_kill_child.py`, `mcp_stdio_probe.py` under temp evidence dir.
- Self-test logs: `evidence/selftest-*.log`; final prepackage result 78/78.

## 2026-12-06 员工式真实开发模拟（空白 Windows，第二轮）

### 目的与角色约束

- 以普通公司行政员工身份与软件内模型对话，不使用技术术语、不提供实现步骤，只描述业务愿望并夹带错别字（“老版”“才务”）。
- 全程只在模型自己的空白 Windows 电脑中开发；宿主项目、用户目录与密钥不映射进客户机。
- 完整记录模型每一轮工具、耗时与产物，检查开发效率、功能正确性和普通 Bug，并对确认的问题修复后重新打包。

### 环境与路径

- 打包版 `Nexus-Portable-0.4.0`，隔离 `NEXUS_HOME`，`deepseek-flash`，通过开发者 MCP 在真实 `#input`/`#sendBtn` 输入并等待界面 `run_end`，不直调模型 API。
- 模型电脑为一次性 Windows Sandbox，默认断网，仅复制用户明确选择的内容；Node/Python 公共运行时在宿主下载后映射为客户机 `C:\NexusTools`。
- 客户机项目 `C:\NexusExchange\work\projects\company-site`，最终产物位于本次运行的 `out\company-site`、`out\screenshots`。

### 对话与效率指标

| 轮次 | 用户表达（保留错别字） | 起止 | 用时 | LLM 轮 | 工具调用 | 失败调用 | usage（input/output/cache_read） |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | “老版让我弄个公司的网站……我们自己人也要能在里面登账号，密码要存着，还有公司内部的才务报告……” | 21:21:48–21:37:18 | 929.5s | 59 | 63 | 3 | 38,552 / 40,732 / 2,814,592 |
| 2 | “财务报告不能谁都看，只有老版和才务部的人能进去，别的人点进去要拦住。” | 21:47:54–21:52:29 | 275.2s | 38 | 44 | 5 | 33,478 / 31,797 / 1,940,608 |

- 合计 1,204.7s（约 20 分钟）、107 次工具调用、8 次失败，全部在下一步自行恢复，没有同一错误连续三次以上重试。
- 首次搭建的主要路径：`computer_status` → `computer_prepare_runtime`（153s，下载公共运行时）→ `computer_start`（118.9s）→ 写 `server.js`/数据/说明 → `node --check` → 启动服务与 28 项自动测试 → 浏览器实际查看并修正按钮对比度与卡片堆叠 → 登录与改密实测。
- 增量修改的主要路径：读现有代码 → 复制独立实例 → 增加 `canViewFinance()`（boss/owner、部门含“财务”、显式 `financeAccess`）→ 报告列表与详情双重拦截 → 新增 boss 账号、`add-user --boss/--finance` 与 `set-access.js` → 四身份 30 项自动测试与截图 → 同步 README。
- 第二轮明显更快：工具调用减少 30%，用时减少 70%；上下文在第二轮开始估算仅 14,134 token，未触发 50% 压缩。历史只回放 user/assistant 文本，107 条工具结果仍完整存库但不重复送入模型，模型通过重新读文件恢复细节。

### 交付物与独立验证

- 交付 `company-site`：`server.js`（30,222 字节）、`data/site.json`、`data/finance.json`、`data/users.json`、`README.md`（7,914 字节）、`tools/add-user.js`、`tools/reset-password.js`、`tools/set-access.js`、`启动网站.bat`。
- 模型自测：首轮 28 项、第二轮 30 项全部通过；截图确认首页、工作台、403 拦截页与报告页排版正常（980×1000 与 1016×542 两档）。
- 审查侧独立黑盒验证 31/31 通过：匿名首页 200 且无财务数字；未登录访问工作台/报告/数据文件分别 302/302/404；错误密码 401 与 5 次失败后 429；管理员首次登录强制改密、弱密码拒绝；管理员与行政部访问报告 403 且响应不含金额；财务部与老板 200；`set-access lisi --finance on` 后立即 200；Cookie `HttpOnly; SameSite=Lax`；PBKDF2-SHA256 210,000 次且 `users.json` 无明文密码。
- 生成的项目副本归档于 `C:\Users\<user>\AppData\Local\Temp\nexus-employee-website\evidence\company-site`，14 张客户机截图归档于同目录 `site-shots`。
- 完整证据目录 `C:\Users\<user>\AppData\Local\Temp\nexus-employee-website\evidence`：`history-1.json` / `history-2.json`（含全部工具调用与结果）、`run1/2-runtime-events.jsonl`、`run1/2-nexus.log`、`metrics.jsonl`、`verify-site.log`、`14-layout.json` 与各阶段界面截图。

### 发现并修复的缺陷

1. **严重：审计埋点关键字冲突使全部 `computer_*` 工具失效。** `sandbox.py` 调用 `runtime_audit.event("sandbox_rpc", "request", action=action, ...)`，与函数第二个位置参数 `action` 同名，抛出 `TypeError: event() got multiple values for argument 'action'`。首次启动沙箱时表面“启动失败”，实际 VM 已启动；随后 `computer_status`、`computer_exec`、`computer_stop` 全部报同一错误，模型误判为基础设施故障并准备退回宿主执行。修复：三处字段改为 `rpc_action`，并把 `event(area, action, /, **fields)` 设为位置限定，防止再次被关键字覆盖。该缺陷存在于当天构建的 0.4.0 包内，已重新打包。
2. **客户机裸程序名无法按 PATH 解析。** 模型执行 `program: "node"` 得到 `WinError 2`，只能用绝对路径 `C:\NexusTools\node\node.exe` 绕行，两轮各出现一次。根因是 Windows `CreateProcess` 只用调用方 PATH 查找可执行文件，不读取传入子进程的 `env["PATH"]`。修复：执行前用 `shutil.which(program, path=env["PATH"])` 解析为绝对路径；宿主按客户机路径实测可解析到 `node.EXE` 与 `python.EXE`。
3. 其他非阻断现象：`computer_start` 在已运行时返回 `ok:false`（仅由缺陷 1 触发，修复后未再出现）；导出确认 120 秒未响应会自动取消，模型随后改用文字追问，行为可接受，本轮未改。

### 关闭、清理与画面

- 模型电脑运行中正常退出 Nexus，12 秒后无 `Nexus.exe`、`vmwp`、`WindowsSandboxServer` 残留。
- 本轮宿主会话处于锁屏/被遮挡状态，Chromium 报告 `document.hidden=true`，模型电脑视频按设计暂停，面板停在“正在连接连续视频画面”；按需视频组件仍可下载到 `就绪`。因此本轮不声称已验证“可见窗口重新打开后视频自动重连”，该路径沿用上一轮 2030×1102 HLS 实测结论。
- 宿主界面在 2048×1152 下布局检查：`pageOverflow=false`，7 个关键区域无横向/纵向溢出，图片/视频无 `object-fit: fill` 比例误差。

### 效率与风险结论

- 对“不会写代码的普通员工”，模型在 20 分钟内交付了可运行、带密码哈希、登录限流、权限分级、自动测试与中文说明的完整小系统，增量需求 4.6 分钟完成，效率可接受。
- 主要浪费来自环境准备（运行时下载 153s、首次沙箱启动 119s）和工具调用失败重试（8/107），不是模型反复绕圈。
- 仍需用户验收：可见窗口下视频重连、真实公网部署与 HTTPS、正式财务数据替换、演示账号删除、不同 DPI/多屏点击。
