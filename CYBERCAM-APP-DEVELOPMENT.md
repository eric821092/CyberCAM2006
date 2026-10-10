# CyberCAM 相機與 AI APP 開發參考

## 已確認可用的基準

2026-10-10，使用者確認 Driver DMS **0.1.18「這版都正確」**。後續 APP 的螢幕方向、相機座標與人臉偵測應以此版實作為參考，保留已正確的螢幕前翻行為。

驗證環境為專案內 `2026-7-31_V1.1.0_CyberCAM_linux-6.6.36_debian13_server.img`、CyberCAM Linux／walnutpi、nncase 2.11。這份指南記錄此環境的實作經驗；`canMV/`、`doc/` 中的 CanMV K230 MicroPython 範例需依 Linux API 改寫。

| 用途 | 直接參考的檔案 |
|---|---|
| 相機、Display、UI 與模型整合順序 | [main.py](app/ai-vision/driver-dms/main.py) |
| 水平鏡像、顯示旋轉、臉框與觸控座標 | [orientation.py](app/ai-vision/driver-dms/orientation.py) |
| 側向／倒向人臉補救、等比例補邊及反算 | [detection.py](app/ai-vision/driver-dms/detection.py) |
| 106 點裁切與模型座標還原 | [landmark.py](app/ai-vision/driver-dms/landmark.py) |
| 方向穩定、校正、無臉暫停及事件計時 | [dms_core.py](app/ai-vision/driver-dms/dms_core.py) |
| 單一實例、再次啟動交接、持久日誌 | [run.sh](app/ai-vision/driver-dms/run.sh) |
| 四方向與前翻的詳細規格 | [ORIENTATION-AND-DETECTION.md](app/ai-vision/driver-dms/ORIENTATION-AND-DETECTION.md) |

## 先分清楚螢幕與相機方向

QMA6100P 安裝在可翻轉螢幕內，相機安裝在裝置本體。螢幕翻轉會改變 IMU，但相機本體不一定旋轉。因此 `direction.get_lcd()` 是 **UI 方向來源**，不能直接當成相機旋轉角度，也不能從相同 IMU 值推論相同相機姿態。

目前程式沒有直接量測鉸鏈狀態；自動補救依影像估計人臉姿態。不要加入「IMU 2 就一定本體倒置」或「相同 IMU 必須使用相同推論旋轉」的假設。

| IMU | 640×480 相機前處理 | 既有顯示旋轉 | 補救推論候選 |
|---|---|---|---|
| 0 | 原始影像 | 不旋轉 | 180° |
| 1 | 原始影像 | 順時針 90° | 順時針 90°後補邊回 640×480 |
| 2 | 軟體水平鏡像 | 不旋轉 | 180° |
| 3 | 原始影像 | 逆時針 90° | 逆時針 90°後補邊回 640×480 |

水平方向另沿用五點上下關係決定相機圖層是否半圈旋轉。UI 與觸控不套用此半圈轉換。方向變更須穩定 `0.75` 秒才更新 `Display.set_rotation()`，同時重設補救搜尋與尚未完成的警示計時。

上表是 DMS 的已驗證組合。其他偵測器應保留螢幕、推論及 UI 座標的區別，並為自己的模型驗證輸入尺寸與物件方向；人臉五點補救只適用於有相應輸出的模型。

## 正確的座標處理順序

1. 相機取得 BGR 640×480 影格，套用既有軟體鏡像。
2. 在 640×480 推論座標執行 RetinaFace。
3. 若需轉正補救，將轉正影像**等比例縮放並補邊回 640×480**。補救偵測的臉框及五點必須先去除補邊、反算縮放及旋轉，回到步驟 2 的座標。
4. 使用同一顯示旋轉／半圈轉換處理相機影像與臉框。
5. 在轉換後影像上，以轉換後臉框裁切執行 192×192 FACE_LANDMARK；106 點也還原到這張顯示影像。
6. 繪製臉框及眼嘴輪廓，再於最終顯示座標繪製文字、溫度與按鈕。
7. 以 `touch_to_frame()` 將面板原始觸控座標轉到相同 UI 座標，最後 `Display.show()`。

不要只旋轉影像卻漏轉臉框，也不要拿補邊後的框直接裁切原始影像。106 點在顯示影像上推論完成後，無須再次套用相機旋轉。

NumPy `rot90()` 正值是逆時針；本專案 IMU 方向值按順時針遞增，所以方向 `1/3` 使用 `k=(-orientation) % 4`。面板原始觸控尺寸為 480×640，另有 `(5 - orientation) % 4` 的面板偏移；直接沿用已測試的 `touch_to_frame()`，勿自行只交換 X／Y。

## 人臉偵測補救與門檻

優先使用原流程。直向原結果信心值至少 `0.9` 時沿用；其餘直向情況及水平方向最多每 `0.5` 秒搜尋一次補救。原本無臉時採用有效補救；已有臉時，補救信心提高至少 `0.1` 可立即採用。

倒向人臉可能回傳高信心但錯誤的五點。水平方向額外允許在連續三次比較中，補救信心至少 `0.9`、提高至少 `0.005`，且 `1 - 信心值` 至少減半後，切換至半圈補救。成功後鎖定補救旋轉，連續三張無有效臉框才重新搜尋；方向改變與相機重新開啟時呼叫 `reset()`。

保留已驗證的 RetinaFace 接受門檻：方向 0／2 為 `0.5`，方向 1／3 為 `0.6`，NMS 為 `0.7`。以上補救選擇條件和接受門檻是不同用途。不要降低門檻來掩蓋側向輸入、座標錯誤或缺少補邊反算。

## 曾經走錯的路

| 做法 | 實際問題 | 採用的方式 |
|---|---|---|
| 把螢幕 IMU 當成本體方向 | 前翻與本體旋轉混淆，破壞原本正確姿態 | UI 由 IMU 決定，人臉推論另處理影像姿態 |
| 直接送 480×640 給目前 FACE_DETECT | 曾完成 API 呼叫卻漏偵測；沒有例外不代表辨識有效 | 轉正後等比例補邊回已驗證的 640×480 |
| 側躺人臉直接推論，最後才旋轉畫面 | 畫面正確但模型看到側臉，漏偵測或點位偏移 | 補救推論先轉正，結果反算後接原顯示流程 |
| 將 IMU 值直接傳給 `np.rot90()` | 方向 1／3 旋轉相反而上下顛倒 | 明確轉換順／逆時針符號 |
| 先畫 UI 再旋轉整張影像 | 相機正向但文字側轉 | UI 在最終顯示座標繪製 |
| 運行中反覆 `set_hmirror()` | 觸發 ISP／MIPI reset、重開相機，曾造成開啟失敗 | 使用軟體水平鏡像與方向穩定判定 |
| 混用 nncase 2.10 與 2.11 | `TensorDesc is already registered` 閃退 | 同一行程共用 nncase 2.11；模型須實測載入及推論 |
| GUI 和終端各啟動一個 APP | 相機 `/dev/video7` 被占用，`Device or resource busy` | 沿用單一實例鎖與交接，另有開啟短暫重試 |
| 不同執行使用者共用同名暫存 WAV | pi 建檔後 GUI root 無法覆寫，曾出現 PermissionError | 音訊暫存檔依 UID 命名 |
| 用單張截圖或一次 API 成功判定完成 | 無法證明各方向點位與連續偵測穩定 | 像素／座標測試、板端模型回放與實機確認一起記錄 |

## 直接重現驗證

本機測試使用 Python、NumPy、OpenCV；walnutpi 與 KPU 回放須在板上執行。

```powershell
python -m unittest discover -s tests
```

板上先退出使用相機／KPU 的 APP，將 `sample_jpg/` 與驗證腳本複製到板上，再執行：

```sh
python3 board_sample_validation.py \
  --sample-dir /tmp/dms-photo-validation/samples \
  --output-dir /tmp/dms-photo-validation/results \
  --app-dir /data/app/driver-dms
```

腳本：[board_sample_validation.py](tests/board_sample_validation.py)。它保留原圖、等比例補邊至 640×480，合成四方向及兩種鏡像狀態，輸出原版／新版點位圖、JSON 與正常／閉眼對照。不會啟動相機或播放警示音；時間條件以模擬時刻送入 `AlertTracker` 驗證。

已完成的照片測試：16／16 有有效臉框與 106 點；8／8 閉眼對照可依既有校正門檻，在模擬 1.5 秒達 WARNING、3 秒達 DANGER。正常 Eye 約 `0.254–0.270`，閉眼約 `0.021–0.060`。這些數值是此測試資料的結果，其他人臉仍使用啟動校正，勿硬編碼這些值當通用門檻。

完整結果與輸出圖：[照片驗證紀錄](diagnostics/sample-photos-0.1.18/README.md)。實機姿態已由使用者確認正確；照片合成測試則是可重現的模型及座標證據，不能代表所有光線、距離與連續影格條件。

## 啟動、日誌與驗收

APP 放在 `/data/app/<app-name>/`，提供 `app.txt`、`run.sh`、主程式與模型資源。以 DMS 的 `run.sh` 為模板時，須將鎖、PID 及暫存路徑改成新 APP 的名稱。鎖避免同 APP 重複啟動；切換不同相機 APP 時仍須先退出原 APP、釋放相機及 Display。

DMS 自 0.1.8 起，由 `run.sh` 將 stdout、stderr 持久寫入 `logs/driver-dms.log`，啟動時若超過 1 MiB 會輪替為 `.log.1`。官方啟動器的 socket 不等於持久日誌；直接執行 `python3 main.py` 也會繞過 `run.sh` 的鎖與日誌。

```sh
tail -n 100 /data/app/driver-dms/logs/driver-dms.log
sudo journalctl -b -1 -k --no-pager | tail -n 100
```

新 APP 驗收時至少確認：前翻／未翻的四方向、相機與 UI 同時正向、點位／框貼合、四方向按鈕觸控、無臉狀態、再次啟動及退出後其他相機 APP 可用。保留已通過的姿態為回歸基準；修改座標流程時先跑固定照片，再做實機確認，並保存版本、IMU、截圖與雜湊。
