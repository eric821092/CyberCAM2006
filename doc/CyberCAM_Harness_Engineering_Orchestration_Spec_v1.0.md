# CyberCAM Harness Engineering 自動化開發平台 — 開發規格書

> **文件版本**：v1.0  
> **建立日期**：2026-10-10  
> **文件狀態**：Implementation-ready Specification（待 P0 環境驗證）  
> **語言**：繁體中文  
> **適用開發環境**：macOS / VS Code / Codex CLI / OpenSpec / Python  
> **目標設備**：01Studio CyberCAM（K230；預計使用既有官方韌體）  
> **文件性質**：**待實作系統之需求與架構**，不是宣稱目前已有完整可運行產品。

---

## 0. 目標摘要與核心決策

### 0.1 核心目標

將現有的「AI Coding 單次產生程式」升級為可追蹤、可驗證、可控管的 **Harness Engineering 開發流程**：

1. 使用者以 Markdown 輸入需求，OpenSpec 建立 Proposal、Design、Specs、Tasks。
2. **Gate 1 人工審查**：核准範圍、技術選型與驗收條件。
3. Codex 於受限制的工作區，自動執行 **實作 → 測試 → 分析錯誤 → 修正 → 重測**。
4. 本機測試自動化；操作 K230 前，必須先取得 **Gate 2 實機授權**。
5. 將測試、執行時間、重試次數、品質與實機證據同步至可視化看板。
6. **Gate 3 人工驗收** 通過後才允許合併與封存變更。
7. 支援暫停、繼續、取消、拒絕、退回修正、失敗升級，以及詳細稽核紀錄。

### 0.2 必須遵守的設計原則

- **Human steers, agents execute**：人工決定目標與有風險的動作，Agent 執行已核准的任務。
- **證據導向**：沒有測試紀錄，不可標成通過；Mock 通過不等於實機通過。
- **有限自動迴圈**：禁止無限自動重試；預設每個任務最多 3 次（可設定）。
- **權限在 Runner 實施**：即使 Codex 輸出「已核准」，也不能繞過外部授權。
- **不破壞官方 CyberCAM**：MVP 不刷韌體、不改系統分割區、不重寫官方 App Server。
- **可恢復**：重啟 Runner 後可從持久化狀態復原；不得重複執行已完成且非冪等的實機操作。
- **分離規格與執行**：OpenSpec 管文件；Codex 負責編碼；Runner 負責工作流程；Dashboard 負責顯示；Test Worker 負責實機測試。

### 0.3 本版不做的事

- 不先部署大型多 Agent 叢集、Kubernetes 或 OpenHands。
- 不要求在 K230 上部署 Codex 或 Harness。
- 不預設任何未經確認的 `walnutpi` / K230 SDK API。
- 不保證能直接取得 CyberCAM LCD 100% 最終合成影像；此為待實機驗證的獨立技術工作項目。
- 不允許 Agent 自行刷機、修改正式系統、直接設定核准狀態或跳過驗收。

---

## 1. 系統定位、使用情境與成功定義

### 1.1 典型使用情境

使用者將已存在的 `docs/SPEC.md`（CyberCAM AI App 規格）交給 Codex，想完成：

- 啟動 App 時顯示設定畫面，選擇是否開啟 RTSP、編碼（H.265/H.264）、FPS、碼率與影像來源。
- 同一 AI App 執行時輸出 LCD 與 VS Code IDE 預覽（依實際支援能力）。
- 使用 H.265 RTSP 將合成後 AI Frame 串流到 iPad。
- 執行單元測試、Lint、規格驗證、Log 蒐集與 K230 實機測試。
- 使用看板隨時檢視任務完成度、測試結果、目前 Loop、剩餘阻塞與人工待辦。

### 1.2 主要角色

| 角色 | 權限及責任 |
| --- | --- |
| Owner / Reviewer | 建立需求、核准規格／實機／最終驗收、查看證據與批准合併 |
| Codex Agent | 在核准工作範圍內讀寫程式、產生測試、診斷與修正錯誤 |
| Harness Runner | 任務調度、狀態機、超時、重試、停止條件、輸出解析、審核檢查 |
| Local Test Worker | 在受限工作區執行 Pytest、Ruff、OpenSpec Validate、Mock/回放測試 |
| K230 Test Worker | 取得外部核准後，SSH 部署測試包、執行、擷取 Log/效能/畫面並復原 |
| Dashboard | 顯示進度、任務、事件、失敗、成本與待人工審核事項 |

### 1.3 成功定義（完成 MVP）

- 能由一份需求文件建立一個變更及任務清單。
- 至少一個任務可經 Codex → Pytest/Ruff → 失敗修復 → 測試通過的自動 Loop。
- 可於 VS Code 看見 OpenSpec 變更進度，在本機查閱 Runner 逐次執行紀錄。
- 审核未通過時 Runner 不會呼叫 K230 SSH Test Worker。
- 三次失敗或無進展時轉 `BLOCKED`，停止自動修正並產生人工待處理事項。
- 所有結果附有 run_id、task_id、測試 log、commit/hash（若適用）及可重現指令。

---

## 2. 技術選型與能力邊界

| 元件 | 選型 | 性質 | MVP |
| --- | --- | --- | --- |
| Coding Agent | OpenAI Codex CLI | 已有開源工具 | 必要 |
| Spec / Change 管理 | Fission-AI OpenSpec | 已有開源工具 | 必要 |
| 版本控制 | Git + feature branch/worktree | 現有工具 | 必要 |
| Python 測試 | Pytest + pytest-mock + Ruff | 現有工具 | 必要 |
| IDE 工作台 | VS Code | 現有工具 | 必要 |
| OpenSpec 視覺化 | `openspec view` 或第三方 OpenSpec Workflow extension | 現有功能／第三方外掛 | 必要（擇一） |
| 自動 Loop 與審核狀態 | Python Harness Runner | **須自行開發** | 必要 |
| Runner 持久化 | SQLite（單機） | 整合開發 | 必要 |
| Web Dashboard | FastAPI + SSE + Web UI | **須自行開發或整合** | 第二階段 |
| Approval Queue | Runner 伺服器端資料庫＋驗證 | **須自行開發** | MVP CLI；第二階段 Web UI |
| K230 Test Worker | SSH / SFTP + 隔離執行帳號 | **須自行開發** | 第二階段 |
| iPad Dashboard | 區網瀏覽器 | 第二階段能力 | 可選 |

> **重要**：OpenSpec 不是 Agent 排程器；VS Code OpenSpec 看板也不是審核授權的可信執行層。以上工具不得混為一談。

### 2.1 已查證的工具介面

- Codex 安裝：`npm install -g @openai/codex`。
- OpenSpec 安裝：`npm install -g @fission-ai/openspec@latest`；要求 Node.js >= 20.19.0。
- OpenSpec 專案初始化：`openspec init --tools codex`。
- Codex 中以 `$openspec-propose`、`$openspec-apply-change` 使用 Skill；`verify` 額外流程需先在 OpenSpec Profile 啟用。
- 可供自動化讀取的 OpenSpec 命令：`openspec list --json`、`openspec status --change <id> --json`、`openspec validate --all --json`、`openspec instructions apply --change <id> --json`。
- Codex 非互動執行可使用 `codex exec`；以 `--json` 擷取事件；自動修正範例採 `--sandbox workspace-write`、`--ask-for-approval never`，**只能用在被隔離且不具實機憑證的程式工作區**。
- VS Code 第三方 OpenSpec Workflow extension 可查看 Proposal、Specs、Tasks 與 Verify；**第三方可用性／版本需以安裝當下實測為準**。

### 2.2 工具來源

1. [OpenAI Harness Engineering 原文](https://openai.com/zh-Hant/index/harness-engineering/)
2. [OpenAI Codex CLI](https://github.com/openai/codex)
3. [OpenAI 官方 Codex Repair Loop 範例](https://developers.openai.com/cookbook/examples/codex/build_iterative_repair_loops_with_codex)
4. [OpenSpec 官方 GitHub](https://github.com/Fission-AI/OpenSpec)
5. [OpenSpec CLI 文件](https://github.com/Fission-AI/OpenSpec/blob/main/docs/cli.md)
6. [OpenSpec Supported Tools](https://github.com/Fission-AI/OpenSpec/blob/main/docs/supported-tools.md)
7. [OpenSpec VS Code Workflow（第三方）](https://github.com/RandyZ/openspec-ext)
8. [OpenSpec UI 只讀 Web 看板（第三方）](https://github.com/ToruAI/openspec-ui)

---

## 3. 整體系統架構

```mermaid
flowchart TD
    U[使用者 / Reviewer] --> SPEC[docs/SPEC.md]
    SPEC --> OS[OpenSpec: Proposal / Design / Specs / Tasks]
    OS --> G1{Gate 1 規格核准?}
    G1 -- 否 --> REQ[修訂需求]
    REQ --> OS
    G1 -- 是 --> RUN[Harness Runner / SQLite]
    RUN --> CODEX[Codex CLI: 程式實作 / 修復]
    CODEX --> TEST[Pytest + Ruff + OpenSpec Validate]
    TEST -- 失敗且可修復 --> RETRY{重試次數 / 是否有進展?}
    RETRY -- 可重試 --> CODEX
    RETRY -- 超限或無進展 --> BLOCK[BLOCKED / 人工處理]
    TEST -- 通過 --> NEED{需要 K230 實機?}
    NEED -- 否 --> REVIEW[成果審查]
    NEED -- 是 --> G2{Gate 2 實機授權?}
    G2 -- 否 --> BLOCK
    G2 -- 是 --> HW[K230 Test Worker]
    HW --> EVID[Log / FPS / 記憶體 / 截圖 / 串流測試]
    EVID --> REVIEW
    REVIEW --> G3{Gate 3 最終驗收?}
    G3 -- 退回 --> RUN
    G3 -- 同意 --> GIT[Merge / Archive（另行核准）]
    RUN --> DB[Dashboard + Audit + Approvals]
    G1 --> DB
    G2 --> DB
    G3 --> DB
    BLOCK --> DB
```

**實作限制**：第一階段 Dashboard 可由 OpenSpec 既有看板與文字/JSON 報表替代，不必等自製 Web UI 完成才可開始開發。

---

## 4. 推薦儲存庫結構

```text
cybercam-project/
├── AGENTS.md                         # 簡潔 Agent 規則
├── docs/
│   ├── SPEC.md                       # CyberCAM App 主規格
│   ├── HARNESS_SPEC.md               # 本文件
│   ├── ARCHITECTURE.md
│   ├── HARDWARE_API.md                # 只記錄已查證的硬體 API
│   └── TEST_MATRIX.md
├── openspec/
│   ├── config.yaml
│   ├── specs/
│   └── changes/
│       └── cybercam-rtsp/
│           ├── proposal.md
│           ├── design.md
│           ├── tasks.md
│           └── specs/
├── src/
│   ├── app/                           # 原 CyberCAM App 程式
│   └── adapters/                      # K230 硬體適配器
├── harness/
│   ├── runner.py                      # 工作狀態 / Loop
│   ├── codex_adapter.py               # 執行 Codex 與事件解析
│   ├── openspec_adapter.py            # 讀取 status/tasks/validate
│   ├── test_runner.py                 # 本地測試
│   ├── approval_service.py            # 核准工作流程
│   ├── policy.py                      # 權限與停止條件
│   ├── models.py                      # Pydantic 資料模型
│   ├── storage.py                     # SQLite
│   ├── dashboard_api.py               # 後續 FastAPI
│   └── workers/
│       └── k230_worker.py             # K230 實機 Test Worker
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── contract/
│   └── hil/                            # Hardware-in-the-loop
├── tools/
│   ├── doctor.py                      # 啟動環境檢查
│   ├── collect_logs.py
│   ├── parse_openspec.py
│   └── export_report.py
├── config/
│   ├── harness.yaml
│   ├── policy.yaml
│   └── hardware.example.yaml          # 不含真正憑證
├── dashboard/                          # 第二階段
│   ├── frontend/
│   └── backend/
├── artifacts/                          # 各 Run 證據，不提交敏感內容
│   └── <run_id>/
├── .env.example
├── pyproject.toml
└── README.md
```

**重要**：`artifacts/`、`.env`、SSH 金鑰與 DB 應正確加入 `.gitignore`；核准 DB 的真實路徑應位於 Agent 可寫工作區之外。

---

## 5. 完整工作流程與狀態機

### 5.1 工作流程

1. `DRAFT`：讀取使用者需求，建立 OpenSpec Change。
2. `SPEC_REVIEW`：等待 Gate 1，審核 Proposal／Design／Specs／Tasks。
3. `READY`：依任務依賴關係選擇可執行項目。
4. `IMPLEMENTING`：執行 Codex；每個任務使用隔離 Git 分支／worktree。
5. `VALIDATING`：執行 OpenSpec Validate、Ruff、Pytest 等檢查。
6. `REPAIRING`：有可修復的失敗且未觸發停止條件時自動迴圈。
7. `AWAITING_HARDWARE_APPROVAL`：需對 K230 實機操作時暫停。
8. `HIL_RUNNING`：K230 Test Worker 執行測試並回收證據。
9. `AWAITING_FINAL_REVIEW`：通過所有必要測試並等待 Gate 3。
10. `ACCEPTED`：人工驗收通過，產出變更摘要。
11. `ARCHIVED`：另行核准合併後，執行 Git Merge 與 OpenSpec Archive。

例外狀態：`BLOCKED`、`FAILED`、`CANCELLED`、`PAUSED`；暫停後繼續回到經檢查的安全狀態。

### 5.2 狀態不變條件

- 未通過 Gate 1，不得轉 `IMPLEMENTING`。
- `HIL_RUNNING` 必須具備未過期且範圍相符的 Gate 2 核准。
- 未有必要測試證據，不得轉 `AWAITING_FINAL_REVIEW`。
- 無 Gate 3 核准，不得將狀態標為 `ACCEPTED`。
- `ARCHIVED` 不能透過 Agent 自行覆寫 DB 狀態達成。
- 任何時點使用者可要求 `PAUSED` 或 `CANCELLED`；取消時安全終止子程序，保留紀錄。

### 5.3 任務依賴與併行

- OpenSpec task 必須具備固定 ID（例如 `P2-T03`），每項含 `depends_on`、驗收條件和測試等級。
- 一個檔案工作區同時最多一個寫入型 Codex 工作；可平行執行互不依賴的只讀檢查。
- K230 實機測試同時最多 1 個工作，避免相機、LCD、VENC 資源衝突。
- 任務變更規格或新增依賴時需回到 Gate 1 或發出架構變更申請。

---

## 6. Auto Loop 規格（Codex → Test → Repair）

### 6.1 Loop 輸入與輸出

**輸入**：批准後的 OpenSpec Task、限制後的 workspace、歷次失敗摘要、測試命令、執行時間/成本上限。  
**輸出**：程式 Diff、測試結果、結構化事件、重試理由、證據摘要與最終任務狀態。

### 6.2 預設策略

| 參數 | 預設值 | 備註 |
| --- | --- | --- |
| `max_attempts_per_task` | 3 | 包含第一次實作；不是 3 次額外重試 |
| `task_timeout_seconds` | 1800 | 超時轉人工審查或失敗 |
| `test_timeout_seconds` | 600 | 依測試類型調整 |
| `max_identical_failures` | 2 | 相同錯誤指紋重複兩次時中止 |
| `max_no_progress_rounds` | 2 | 測試通過數/錯誤數無改善即停止 |
| `max_total_run_minutes` | 120 | 每次 Run 的整體上限 |
| `max_concurrent_codex_jobs` | 1 | MVP 保守設定 |
| `max_concurrent_k230_jobs` | 1 | 硬體共用資源 |
| `max_changed_files_per_task` | 20 | 超標轉架構／範圍確認 |
| `network_access` | disabled by default | 不可為方便調 API 而打開所有網路權限 |

數值均為**初始建議值**，不是官方效能保證。

### 6.3 停止條件

任一成立即終止當前自動 Loop：

- 所有必要測試通過 → `VALIDATED`。
- 超過嘗試次數、時間或成本限制 → `BLOCKED`。
- 重複同一失敗／修復無進展 → `BLOCKED`。
- 發現 SDK API 不存在、規格矛盾、需求改變 → `AWAITING_DESIGN_APPROVAL`。
- 需要執行未經批准的 K230 操作 → `AWAITING_HARDWARE_APPROVAL`。
- 涉及韌體刷寫、危險系統變更、金鑰暴露 → `SECURITY_BLOCKED`。
- 使用者取消／暫停、Runner 遭遇致命錯誤。

### 6.4 最小控制程式偽碼

```python
# 架構偽碼，不是可直接執行的完整 Harness
for task in scheduler.ready_tasks(approved_only=True):
    for attempt in range(1, policy.max_attempts_per_task + 1):
        policy.assert_local_execution_allowed(task)
        result = codex.run_task(task, sandbox="workspace-write")
        checks = tests.run_local_suite(task)
        evidence.save(task, attempt, result, checks)

        if checks.all_required_passed:
            if task.requires_hil:
                approvals.enqueue_gate2(task)
                state.set(task, "AWAITING_HARDWARE_APPROVAL")
            else:
                state.set(task, "VALIDATED")
            break

        if policy.must_stop(task, attempt, checks):
            state.set(task, "BLOCKED")
            approvals.enqueue_escalation(task, checks)
            break

        task = repair_context.with_failure_report(task, checks)

    if state.get(task) == "BLOCKED":
        scheduler.pause_dependent_tasks(task)
```

### 6.5 Codex 命令（Runner 使用）

```bash
# 僅限無 SSH 憑證、無敏感資料的隔離 Git worktree
codex exec \
  --sandbox workspace-write \
  --ask-for-approval never \
  --json \
  "完成已核准任務 P1-T01；不可進行硬體操作；執行指定本地測試並回報"
```

開發時須將 JSON event stream 記錄到 `artifacts/<run_id>/codex-events.jsonl`，並由解析器提取工序資訊。不要依賴 Codex 自述作為唯一成功依據；以子程序 exit code、真實測試結果與可追溯輸出為準。

---

## 7. 人工 Gate／待確認項目與授權模型

### 7.1 人工關卡矩陣

| Gate | 時機 | 必須提供給使用者的資訊 | 可執行動作 |
| --- | --- | --- | --- |
| G1 規格／設計 | 規劃完成 | 需求、Design、Tasks、風險、API 未確認事項 | 核准／退回／要求補充 |
| G1b 架構變更 | 發現原 API/設計不可行 | 變更提議、替代方案、影響範圍 | 核准／拒絕 |
| G2 K230 實機 | 任何具有副作用的設備操作前 | 主機、測試命令、檔案路徑、預期風險、還原方案 | 單次核准／拒絕 |
| G2b 風險升級 | 需要重啟、驅動更新或刷機等 | 明確命令、備份、復原、影響 | 額外授權（MVP 預設禁止） |
| G3 成果驗收 | 所有必要證據齊備 | Code Diff、測試結果、畫面、FPS、延遲、已知限制 | 驗收／退回 |
| G4 合併封存 | G3 通過 | Merge 目標、變更清單、Release Note | 合併／保留分支 |

**安全決策**：不將「授權部署測試」視為「授權刷機或修改系統」。權限應精細分開。

### 7.2 執行權限分級

**Level A — 自動允許**

- 修改受限 Git worktree 檔案、建立單元測試、執行本地 Pytest/Ruff/OpenSpec Validate。
- 寫入執行產物到指定 `artifacts/`。
- 讀取已公開的技術文件（如果允許網路，需另有限制）。

**Level B — Gate 2 核准後允許**

- 上傳特定測試 App 到 K230 白名單路徑。
- 在限定時間內執行指定測試命令。
- 收集非敏感的 FPS、Log、記憶體與影像證據。

**Level C — 預設禁止，需專項授權**

- 修改韌體、分割區、Bootloader、systemd 系統服務、網路／SSH 設定。
- 任意 `rm -rf`、覆寫系統設定、訪問公司內部主機或未授權 IP。
- 導出 SSH Key、API Key、憑證或其他機密資訊。

### 7.3 核准必須由 Runner 驗證

每筆 `Approval` 至少包含：

```json
{
  "approval_id": "apr_000123",
  "run_id": "run_20261010_001",
  "gate": "G2_HARDWARE",
  "status": "PENDING",
  "requested_action": "deploy-and-test",
  "target": "k230-test-device",
  "allowed_commands_hash": "sha256:<computed-by-runner>",
  "scope": {"paths": ["/data/app/harness_test/"], "max_seconds": 300},
  "approved_by": null,
  "approved_at": null,
  "expires_at": null
}
```

以上是**預定資料契約範例**，非現有 API 回傳。

- 使用者身分由 Dashboard／審核 API 驗證；Agent 不可寫入 `approved_by`。
- DB 不得放在 Codex 可修改的 worktree 內，並須有 OS 權限隔離。
- 核准要綁定 `run_id`、命令與目標路徑雜湊；內容變更須重新批准。
- 核准一次性使用，逾時失效；拒絕應留下理由與事件時間。
- CLI MVP 可人工執行 `harness approve <approval-id>`，但此命令只供使用者帳號執行，不可讓 Agent 呼叫。

---

## 8. 可視化 Dashboard 規格

### 8.1 最小可視化版本（Phase A）

- 使用 `openspec view` 或 VS Code OpenSpec Workflow extension 查看變更與規格進度。
- 本機 CLI 顯示 Runner 目前 Run、執行狀態、任務完成數、失敗數、重試次數。
- 所有測試報告、差異、審核事項儲存在可開啟的 Markdown / JSON / HTML 檔案中。
- **不要求 Phase A 已具備可按下 Approve 的 Web UI**。

### 8.2 Web Dashboard（Phase B）

首頁至少顯示：

1. 專案與 Run 選擇器、目前狀態、開始時間及總進度。
2. Phase/Task 看板（TODO / RUNNING / VALIDATING / BLOCKED / DONE）。
3. Auto Loop 即時狀態：第幾輪、目前執行指令、等待中的測試。
4. 測試狀態：Pytest、Ruff、OpenSpec、K230 HIL、RTSP。
5. 人工審核佇列：Gate、風險、詳細命令、允許／退回／拒絕。
6. Log Viewer：過濾 run_id/task_id/severity，查看 Codex 事件與失敗原因。
7. 成果證據：測試報告、FPS 走勢、截圖及 iPad 播放驗收紀錄。
8. Stop/Pause/Resume、匯出驗收報告、查看 Git Diff。

### 8.3 Dashboard 示意草圖

```text
┌──────────────────────────────────────────────────────────────────┐
│ CyberCAM Harness  [run_001]   ● WAITING_APPROVAL  [暫停] [取消] │
├──────────────────────────────────────────────────────────────────┤
│ 任務 13/39  33% │ Auto Loop Round 2/3 │ Blocked 1 │ 待審核 1 │
├──────────────────────────────────────────────────────────────────┤
│ P0 API 探測        ██████████ 8/8                              │
│ P1 啟動設定        ██████░░░░ 5/8                               │
│ P2 LCD / IDE       ░░░░░░░░░░ 0/6                               │
│ P3 H.265 RTSP      ░░░░░░░░░░ 0/10                              │
│ P4 HIL 整合        ░░░░░░░░░░ 0/7                               │
├──────────────────────────────────────────────────────────────────┤
│ 待人工審核 G2：允許在 K230 執行 H.265 編碼器測試？             │
│ 目標: k230-test-device / 位置: /data/app/harness_test/         │
│ [查看命令與風險] [批准此測試] [退回] [拒絕]                     │
├──────────────────────────────────────────────────────────────────┤
│ 事件 Timeline: Codex 實作 → Pytest Fail → Fix → Tests Pass ... │
└──────────────────────────────────────────────────────────────────┘
```

> 上圖與階段進度為**示意資料**，不得當成目前真實執行進度。

### 8.4 進度與品質指標

- `task_completion_ratio = accepted_tasks / total_tasks`，只算已驗證完成任務，不計 Codex 自述完成。
- `planning_ratio = done_artifacts / required_artifacts`；**規格完成度與程式完成度應分開顯示**。
- `first_pass_rate`、`repair_attempt_count`、`blocked_count`、`reopened_tasks`。
- `elapsed_seconds`、`codex_invocations`、`tokens/cost`（僅在 CLI 提供可信數據時記錄）。
- `test_pass_rate`、`hil_pass_rate`、`rtsp_connection_success`。
- K230：`ai_fps`、`lcd_fps`、`encoder_fps`、`rss_mb`、`stream_bitrate`、`dropped_frames`、`end_to_end_latency_ms`（實測可得時）。
- UI 上需要標記每個數字來源：**測試量測／Runner 計算／人工輸入／估算**。

---

## 9. Runner 資料結構與 API 契約

### 9.1 核心資料表（SQLite MVP）

| 表格 | 最少欄位 |
| --- | --- |
| `projects` | id, name, repo_path, created_at |
| `runs` | id, project_id, change_id, status, started_at, ended_at, policy_snapshot |
| `tasks` | id, run_id, spec_task_id, title, status, attempt, requires_hil, depends_on |
| `attempts` | id, task_id, attempt_no, start/end, outcome, log_path, diff_hash, failure_fingerprint |
| `checks` | id, attempt_id, check_type, outcome, duration_ms, evidence_path |
| `approvals` | id, run_id, task_id, gate, status, requested_action, scope_hash, requester, reviewer, expiry |
| `events` | id, run_id, task_id, time, type, severity, payload_redacted |
| `evidence` | id, run_id, task_id, type, path, sha256, acquired_at, source |

所有資料表使用遷移腳本管理；事件 append-only，審核不得透過 Agent 工作區修改。

### 9.2 Runner 命令（規劃介面，需開發）

```bash
# 下列 harness 命令是「待開發 CLI 契約」，不是已安裝可用工具
harness doctor
harness plan --change cybercam-rtsp
harness run --change cybercam-rtsp
harness status --run <run-id>
harness approvals --pending
harness approve <approval-id>        # 人工終端互動，必須驗證操作者
harness reject <approval-id> --reason "..."
harness pause --run <run-id>
harness resume --run <run-id>
harness cancel --run <run-id>
harness report --run <run-id> --format markdown
```

### 9.3 Web API（規劃介面）

```text
GET    /api/projects
GET    /api/runs
GET    /api/runs/{run_id}
GET    /api/runs/{run_id}/tasks
GET    /api/runs/{run_id}/events
GET    /api/runs/{run_id}/stream          # SSE
GET    /api/approvals?status=pending
POST   /api/approvals/{id}/approve       # 身分驗證 + CSRF 防護
POST   /api/approvals/{id}/reject
POST   /api/runs/{id}/pause
POST   /api/runs/{id}/resume
POST   /api/runs/{id}/cancel
GET    /api/runs/{run_id}/evidence
GET    /api/runs/{run_id}/report
```

Web API 必須具有**身分驗證、CSRF 防護、輸入驗證、最小權限**；MVP 優先監聽 `127.0.0.1`，若要開放 iPad 存取再增加反向代理與 HTTPS。

### 9.4 Runner 事件 Schema

```json
{
  "event_id": "evt_00042",
  "timestamp": "2026-10-10T10:20:39+08:00",
  "run_id": "run_20261010_001",
  "task_id": "P1-T03",
  "attempt": 2,
  "event_type": "TEST_FAILED",
  "severity": "warning",
  "source": "pytest",
  "summary": "2 tests failed",
  "evidence_ref": "artifacts/run_20261010_001/pytest-2.xml"
}
```

---

## 10. K230 實機測試（Hardware-in-the-loop）

### 10.1 基本原則

- Harness Runner 部署在 Mac／Linux；K230 只運行測試 App 與遠端命令。
- 使用專用設備帳號與限定的 SSH Key，盡可能白名單化可執行命令。
- Agent 執行環境**不能直接持有 K230 SSH 金鑰**。
- 由 K230 Worker 根據核准紀錄執行，先檢查目標機、上傳目錄、允許命令雜湊與 TTL。
- 實機測試應盡可能不影響既有 App，並提供停止／清理及回復程序。

### 10.2 實機步驟

1. 運行前蒐集：K230 型號、韌體、Kernel、可用磁碟、目前程序、相機／顯示／編碼器使用情況。
2. 確認已有 Gate 2 授權，並執行部署前檢查。
3. 將測試檔上傳至指定的非系統區域（例如 `/data/app/harness_test/`；實際需先探測路徑）。
4. 啟動指定測試程序，限制時間、CPU/RAM（如環境支援）、記錄 stdout/stderr。
5. 收集必要證據：啟動狀態、RTSP URL、Codec、FPS、RSS、CPU、畫面、錯誤與退出碼。
6. RTSP 測試由外部客戶端接收與解碼；H.265 相容性必須實際驗證。
7. 停止測試、釋放資源、檢查殘留程序；失敗也須執行 cleanup。
8. 彙整 `hil_report.json` 與 `hil_report.md`，交給 Gate 3。

### 10.3 CyberCAM 測試矩陣

| 測試 ID | 項目 | 驗收條件 |
| --- | --- | --- |
| HIL-01 | App 啟動設定 | 串流關閉與開啟皆能進入 App，設定可保存 |
| HIL-02 | LCD 畫面 | App 原本功能、AI 標示正常，不因串流而黑屏 |
| HIL-03 | IDE 預覽 | 顯示與 App 同來源之 AI 合成影像；記錄差異 |
| HIL-04 | H.265 RTSP | 可由外部客戶端連線、解碼、看到 AI 框與文字 |
| HIL-05 | 停止／重啟 | 正常釋放 VENC/Socket/Camera，重新進入 App 可再串流 |
| HIL-06 | 30 分鐘穩定性 | 無 Crash／無無限制成長的 RSS；實際 FPS 與 dropped frames 記錄 |
| HIL-07 | 僅影像 vs LCD 鏡像 | 明確標示哪些 LCD UI 圖層未包含，避免誤宣稱 100% 鏡像 |
| HIL-08 | iPad 播放 | 記錄使用的播放 App、Codec 支援、Wi-Fi 與延遲實測 |

**暫定非硬性效能目標**（需要 P0 Baseline 才能定值）：AI FPS 下降幅度、串流端到端延遲、最低穩定 FPS、記憶體上限、30 分鐘穩定性。嚴禁在未量測基準前宣稱已達標。

---

## 11. 測試策略、驗收 Gate 與 Evidence

### 11.1 測試分層

| 層 | 測試內容 | 是否自動 | 能證明什麼 |
| --- | --- | --- | --- |
| Static | Ruff、格式、結構、禁用 API 掃描 | 是 | 程式基本品質 |
| Spec | OpenSpec `validate --all --json` | 是 | 規格形式有效（非功能正確） |
| Unit | Pytest + K230 Mock | 是 | 業務邏輯與例外處理 |
| Integration | Codex Runner / DB / CLI 端到端 | 是 | 工作流程可運行 |
| Contract | JSON Schema / API、Approval Gate | 是 | 權限與資料格式符合契約 |
| HIL | 實際 K230 App / RTSP / OSD | 核准後 | 硬體實際行為 |
| Acceptance | iPad 顯示、人工操作感受 | 人工 | 使用者需求達成程度 |

### 11.2 每個任務的 Definition of Done

- 任務連結至已批准的規格及 Task ID。
- 有可驗證的 Acceptance Criteria，且相應測試存在。
- Ruff/單元測試/契約測試通過。
- 未用不存在的硬體 API；若硬體能力未知，保留明確 Adapter 和未驗證標記。
- 實機任務須具 HIL 結果；未執行不得標為 HIL PASS。
- 證據內含版本、輸出、時間、限制、重現步驟及已知問題。
- Git Diff 經審查，沒有憑證或系統破壞性操作。

### 11.3 建議 Evidence 結構

```text
artifacts/<run_id>/
├── manifest.json
├── codex-events.jsonl
├── attempts/
│   └── <task_id>/attempt-01/
│       ├── prompt.txt
│       ├── command.json
│       ├── stdout.log
│       ├── stderr.log
│       ├── pytest.xml
│       ├── ruff.json
│       ├── diff.patch
│       └── summary.json
├── hil/
│   ├── device_facts.json
│   ├── hil_report.json
│   ├── rtsp_probe.json
│   ├── ai_fps.csv
│   └── screenshots/
└── acceptance_report.md
```

產物需遮蔽 Token、Private IP 等敏感資訊（私有 IP 是否敏感依部署環境判斷）；如需保存原始日誌，應以明確權限與保留週期管控。

---

## 12. 安全設計與失敗復原

### 12.1 必須防範

- Prompt injection 誘導 Codex 跳過 Gate、取得 SSH 金鑰、執行危險指令。
- Agent 將 `approved=false` 改成 `true` 或直接修改 SQLite DB。
- 審核批准的是命令 A，執行時卻替換成命令 B（TOCTOU）。
- 使用者取消後子程序、RTSP 或遠端 App 未停止。
- 測試失敗時無上限重試、累積費用或佔用 K230 VENC。
- 日誌包含憑證、個資或公司內部機密。
- 多個 worker 同時佔用 K230 的 LCD/ISP/Camera。

### 12.2 技術防線

- Codex Runner 使用 sandbox、隔離工作區、最小授權；不得使用 `danger-full-access` 作為預設。
- 容器化 Runner 時，審核 API / DB / SSH 私鑰**不掛載給 Agent 容器**。
- 執行白名單和檔案路徑使用 canonicalize，擋掉 path traversal 與 symlink 攻擊。
- 子程序 timeout、Process Group 終止與 kill-after-grace；硬體 Worker finally cleanup。
- `approve` 之前呈現命令與參數快照；執行前重新比對 SHA256。
- 僅允許明確的測試工作路徑；禁止自動上傳到 `/boot`、`/etc`、分割區裝置。
- 實機操作要有全域鎖、唯一測試設備識別與人工取消功能。
- 所有人工決策留在不可由 Agent 改寫的 audit log。

### 12.3 異常場景

| 情境 | 系統行為 |
| --- | --- |
| Codex CLI 異常退出 | 保存 stderr，視為失敗，不自動宣稱通過 |
| Pytest 永久卡住 | timeout，中止測試，進入重試或 Blocked |
| 相同錯誤重複 | 達門檻後停止，產生待人工處理事件 |
| SSH 斷線 | 避免盲目重跑有副作用操作，先查設備狀態 |
| K230 運行 App 崩潰 | 先 cleanup，再標 HIL FAIL 並附證據 |
| 使用者未核准 | 保持等待，禁止有副作用的操作 |
| 使用者拒絕 | 標記 REJECTED/ BLOCKED 並記錄理由 |
| 中途重啟 Runner | 讀取 DB 狀態與 lease，檢查僵屍程序後安全恢復 |

---

## 13. 安裝與啟動步驟（MVP）

### Step 0：預先準備

- MacBook Air 或 Linux 主機具備 Git、Python 3、Node.js >= 20.19.0、npm、VS Code。
- 已有 CyberCAM App Git 專案與 Markdown 主規格。
- 不需要先接上 K230；先完成純軟體 Loop。

### Step 1：安裝工具

```bash
# macOS / Linux：需先確保 Node.js >= 20.19.0
node --version
npm --version
python3 --version
git --version

npm install -g @openai/codex
npm install -g @fission-ai/openspec@latest

codex --version
openspec --version
```

### Step 2：在現有專案初始化 OpenSpec

```bash
cd /path/to/your/cybercam-project
# 建議在乾淨 Git 工作區執行
openspec init --tools codex

# 如需 verify：透過互動式配置選擇擴充工作流程
openspec config profile
openspec update

# 目前變更列表及結構驗證
openspec list --json
openspec validate --all --json
```

### Step 3：建立 Python 測試環境

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install pytest pytest-mock ruff pydantic pyyaml

python -m pytest -q
ruff check .
```

`pytest` 在尚無測試時可能回傳無測試的非零狀態；此時應先建立基本測試，不可誤判成硬體不支援。

### Step 4：產生規格變更與 Tasks

在 Codex 對話輸入（不是 Shell）：

```text
$openspec-propose

請閱讀 docs/SPEC.md 與 docs/HARNESS_SPEC.md，
建立 cybercam-rtsp 變更之 Proposal、Design、Specs、Tasks。
任務必須含 Task ID、依賴、驗收標準、Mock/HIL 區分。
規劃完成後停止，等待 Gate 1 人工審核。
```

### Step 5：人工核准 Gate 1

- 閱讀 `openspec/changes/cybercam-rtsp/` 下的規格與 Design。
- 確認任務、風險、測試指標、硬體 API 未知事項。
- 使用者核准後，才能把 Change 標成 `APPROVED`（由 Runner 保管）。

### Step 6：開發 Runner 基本功能

依第 15 節開發順序完成本地閉環：

- `codex_adapter.py`：啟動 `codex exec`、解析事件、處理超時。
- `test_runner.py`：執行 pytest/ruff/openspec 並讀取退出碼。
- `runner.py`：Loop、停止條件、依賴與工作狀態。
- `storage.py`：SQLite 結構與事件。
- `approval_service.py`：Gate 1/Gate 2/Gate 3，**在外部權限層實施**。
- CLI 進度與 Markdown 報告。

### Step 7：啟用可視化

```bash
# OpenSpec 自帶終端互動式檢視
openspec view
```

可選擇安裝第三方 [OpenSpec Workflow（VS Code / Open VSX）](https://github.com/RandyZ/openspec-ext)，但安裝來源、相容性與行為需實測。它只是查看規格與任務的介面，**不負責授權 Runner 的硬體操作**。

### Step 8：逐步導入 K230

在 Runner 完成 local loop、Approval Gate 的自動測試後，才開發 SSH K230 Worker，於實機執行前要求 Gate 2 核准。第一輪先執行只讀探測，再測試能安全啟停的獨立 App，不要直接測試刷機或系統服務。

---

## 14. Runner 設定建議（規劃中的 `config/harness.yaml`）

```yaml
project:
  name: cybercam-app
  spec_file: docs/SPEC.md
  openspec_change: cybercam-rtsp

agent:
  command: codex
  mode: exec
  sandbox: workspace-write
  approval_policy: never          # 只適用隔離的本地實作工作區
  max_concurrent_jobs: 1

loop:
  max_attempts_per_task: 3
  task_timeout_seconds: 1800
  test_timeout_seconds: 600
  max_identical_failures: 2
  max_no_progress_rounds: 2
  max_total_run_minutes: 120

tests:
  commands:
    - ["python", "-m", "pytest", "-q", "tests/unit", "tests/contract"]
    - ["ruff", "check", "."]
    - ["openspec", "validate", "--all", "--json"]

approvals:
  spec_review_required: true
  k230_deploy_required: true
  final_review_required: true
  merge_required: true

k230:
  enabled: false                 # 第二階段核准後才啟用
  max_concurrent_jobs: 1
  timeout_seconds: 300
  allowed_upload_root: /data/app/harness_test

observability:
  save_event_jsonl: true
  save_test_evidence: true
  redact_secrets: true
  export_markdown_report: true
```

> `harness.yaml` 是自訂 Runner 的**需求格式**，不是 Codex／OpenSpec 原生支援的設定檔。上例需由 Runner 程式實作解析、驗證與執行。

---

## 15. 實施 Roadmap、交付物與驗收

| 里程碑 | 工作 | 交付物 | 通過條件 |
| --- | --- | --- | --- |
| **M0** 環境盤點 | 工具安裝、SDK 記錄、Git 清理 | `doctor` 報告、版本清單 | 可以使用 Codex / OpenSpec / Pytest |
| **M1** Spec Flow | 需求→Proposal/Design/Tasks | `openspec/changes/*` | 人工審核 Gate 1 可保存 |
| **M2** Runner Loop | Codex 執行、測試、修正、停止 | Runner CLI、SQLite、單元測試 | 人工製造錯誤後能自動修正；達上限停止 |
| **M3** 進度可視化 | VS Code 檢視、Runner CLI、測試 Evidence | 狀態／報表 | 任務、重試、Blocked、待審核可查 |
| **M4** Approval Gate | RBAC、命令快照、核准與拒絕 | Approval Service | Agent 無法自行核准，拒絕即不能執行 |
| **M5** K230 Worker | SSH 隔離、部署、執行與 cleanup | HIL Pipeline | 核准後可跑單一安全測試並回收 Log |
| **M6** Web Dashboard | Web UI、SSE、Approvals | Dashboard | Mac / iPad 讀取真實狀態，能審核但不可越權 |
| **M7** CyberCAM RTSP | AI 合成影像、H.265、RTSP、iPad 驗證 | CyberCAM App | HIL / iPad 驗收符合已批准標準 |

### 15.1 MVP 交付優先順序

**第一輪**：M0 → M1 → M2 → M3（CLI/VS Code）→ M4。  
**第二輪**：M5（K230 實機）→ M6（Web Dashboard）。  
**產品驗證**：M7 可在 M5 就緒後執行，不必等待完整 Web UI。

### 15.2 每階段需有的人工檢查點

- M1：Gate 1 規格核准。
- M2：第一次自動 Loop 安全政策驗收。
- M4：模擬惡意 Agent 要求跳過 Gate 的安全測試。
- M5：首次 K230 部署需批准具體檔案與命令。
- M6：Web API 驗證、拒絕權限與核准過期測試。
- M7：iPad 播放、FPS 與畫面人工驗收；最後才合併。

---

## 16. 驗收測試案例（Harness 平台）

### 16.1 功能案例

| ID | 案例 | 預期結果 |
| --- | --- | --- |
| HT-001 | 需求文件建立 Proposal | 可見 proposal/design/specs/tasks |
| HT-002 | 未通過 Gate 1 嘗試執行 Codex | Runner 拒絕 |
| HT-003 | 本地測試失敗，首次修復成功 | 自動重測通過，保存兩輪證據 |
| HT-004 | 同一錯誤重複兩次 | 轉 BLOCKED，產生人工待辦 |
| HT-005 | 超出時間/重試限制 | 停止工作、保留錯誤與 Diff |
| HT-006 | 未核准 Gate 2 嘗試 SSH | 嚴格拒絕且不建立 SSH 連線 |
| HT-007 | Agent 修改本地 `approval.json` | 不能影響外部授權狀態 |
| HT-008 | 審核後修改部署命令 | 命令雜湊不符，授權失效 |
| HT-009 | Runner 在中途中斷重啟 | 狀態可恢復，不重複副作用 |
| HT-010 | K230 測試失敗 | 清理資源並標 HIL FAIL |
| HT-011 | 全部測試通過但 Gate 3 未核准 | 不得合併 / Archive |
| HT-012 | Web 未登入進行 Approve | 401/403，無副作用 |
| HT-013 | Dashboard 顯示進度 | 統計與 DB/測試證據一致 |
| HT-014 | 使用者取消 Run | 子程序和遠端測試可安全中止 |
| HT-015 | Secret 出現在測試 stdout | Dashboard 與一般報告遮蔽敏感內容 |

### 16.2 程式品質

- 各模組都有單元／契約測試；Approval 核心模組需要高覆蓋率及明確拒絕案例。
- 測試使用固定 fixtures；硬體測試與本機 Mock 完全分層。
- CI 在 `main` 合併前執行 Ruff、Pytest、OpenSpec Validate；禁止失敗仍自動合併。
- 所有未知或需要實機確認的假設應在 Issue/Task 中明確列示。

---

## 17. AGENTS.md 建議內容（複製到儲存庫根目錄）

```markdown
# CyberCAM Agent Rules

1. 先閱讀 docs/SPEC.md、對應 OpenSpec Change 的 Tasks 與必要技術文件。
2. 不可臆造 K230/walnutpi API；未知能力要標記 NEEDS_HIL_VERIFICATION。
3. 僅實作已核准的單一 Task，避免跨任務大幅改動。
4. 程式修改需附可自動執行的測試；失敗需保留具體 Log。
5. 只能在提供的隔離 Git worktree 操作；不得直接操作 K230。
6. 不得修改 Approval Store、審核狀態或繞過 Harness Runner。
7. 不得刷機、修改系統服務／分割區、刪除設備系統檔案。
8. 本地驗證通過不代表硬體驗收；只報告實際已執行的測試。
9. 每次任務結束需輸出：Diff 概要、測試結果、未解決風險、下一步。
10. 達到 Loop 上限、規格衝突或權限不足時停止並提出人工確認事項。
```

**注意**：AGENTS.md 僅是開發指示；真正的執行權限必須由 OS sandbox、Runner 與 Approval API 實施，不能當成安全邊界。

---

## 18. 交給 Codex 的第一個實作指令

以下可作為建立 Harness 平台時的第一段指令：

```text
請在「現有 CyberCAM App Git 專案」中，依照
`docs/HARNESS_SPEC.md` 建立 Harness Engineering MVP。

請遵守以下順序：
1. 只進行唯讀盤點：環境、OpenSpec、Codex、Git、現有測試。
2. 產生 implementation plan，將 M0～M4 拆分為小任務。
3. 首先開發可測的 Runner 核心：狀態機、SQLite、CodexAdapter、
   TestRunner、ApprovalService；優先使用假 Codex 測試替身。
4. 對自動 Loop、超時、重試、重複失敗、取消、重啟恢復建立測試。
5. 加入 OpenSpec CLI --json 同步與本機進度檢視。
6. 建立 Gate 1/2/3 審核機制，讓 Agent 無法自行核准。
7. 未取得人工授權以前，不執行任何 K230 SSH、刷機、系統變更。
8. 實作過程需遵循 TDD；每完成一任務跑 Pytest、Ruff 與 Spec Validate。
9. 每個任務生成 Diff、Log、測試證據；超過 3 次失敗即停止。
10. 先完成純本機 MVP 的端到端展示，再提出 K230 Worker 的變更方案。

目前只執行「盤點 + OpenSpec Proposal/Design/Tasks」，完成後等待
Gate 1 人工核准，不要直接執行自動部署或修改設備。
```

---

## 19. 開發與上線決策紀錄（ADR）

| ADR | 決策 | 原因 |
| --- | --- | --- |
| ADR-001 | Codex CLI + OpenSpec，先不部署 OpenHands | 降低維運與工具重疊，專注閉環實測 |
| ADR-002 | Python Runner 控制 Auto Loop | 易於整合 Pytest、SSH、SQLite 與既有 Python 開發 |
| ADR-003 | Approval 與 Agent 工作區隔離 | 防止 Agent 修改自己的授權 |
| ADR-004 | 先本機 Test，後 K230 HIL | 降低硬體風險、縮短自動迴圈 |
| ADR-005 | 先 CLI/VS Code 看板，後 Web | 避免 UI 開發阻塞 Harness 核心 |
| ADR-006 | 最初每個 Task 最多 3 次嘗試 | 限制成本，及早發現規格／工具缺口 |
| ADR-007 | M7 先驗證 AI Frame 串流 | 真正 LCD 100% 合成擷取尚無可靠實測證據 |
| ADR-008 | 最終合併需要額外核准 | 保持主分支與規格封存可控 |

---

## 20. 待確認事項清單

正式開發前，需透過 P0 / Gate 1 確認：

- [ ] 目前 CyberCAM 韌體版本、作業系統、SSH 與目標 App 目錄。
- [ ] 既有 CyberCAM App 的 `run.sh`、`main.py` 與啟動行為。
- [ ] `walnutpi.Display.show` / `IDE.show` 可用環境與實際 API。
- [ ] K230 H.265 VENC 在目前 Linux/Python Runtime 是否可用。
- [ ] RTSP Server 能否與現有相機／LCD 同時使用。
- [ ] iPad 端使用 VLC 或其他支援 H.265 RTSP 的播放器。
- [ ] 能否擷取真實完整 LCD 合成畫面（不只是 AI Frame）。
- [ ] 開發主機的 Codex 授權方式、版本與 CLI flags。
- [ ] 使用者是否要讓 Web Dashboard 透過區域網路供 iPad 訪問。
- [ ] 實機設備的測試用帳號、隔離上傳目錄與允許命令。

**本文件驗收準則**：如果可按本文件建立完整本機 Harness Loop，顯示任務進度與審核項目，且未經批准絕不觸發 K230 有副作用的動作，即達成平台 MVP；H.265 串流功能本身是下一個被該平台開發與驗證的應用工作。

---

## 附錄 A：立即執行的最小檢查清單

- [ ] 將本文件放置為 `docs/HARNESS_SPEC.md`。
- [ ] 將 CyberCAM App 功能規格放置為 `docs/SPEC.md`。
- [ ] `node --version`、`codex --version`、`openspec --version` 均正常。
- [ ] `openspec init --tools codex` 後可產出 OpenSpec 目錄。
- [ ] Git 建立安全的開發分支與備份點。
- [ ] Codex 先生成 OpenSpec 變更，不立即開始動硬體。
- [ ] 人工審核 Proposal/Design/Tasks 後核准 Gate 1。
- [ ] 先做 Runner 的 Mock 自動 Loop 與 Approval 安全測試。
- [ ] 本機 Loop 能保存清楚的進度與失敗證據。
- [ ] 只有通過 Gate 2，才逐步接入 K230 實機測試。

---

*文件結束。所有「規劃 API、Runner CLI、Dashboard 與資料模型」均需依本規格開發；不得與現有官方 Codex／OpenSpec 功能混淆。*
