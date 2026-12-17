# CyberCAM 駕駛監控 DMS

本文件是 `driver-dms` 唯一維護說明，整合安裝、操作、方向／偵測規格、RTSP 與 HTTP 串流、診斷、部署及版本紀錄。

## 專案概述說明

CyberCAM Driver DMS 是運行於官方 Debian 映像檔的獨立駕駛監控 APP。它使用映像檔內的 RetinaFace KPU 模型偵測人臉，再以 Kendryte `face_landmark.kmodel` 取得 106 個關鍵點，據此計算眼睛與嘴巴比例、判定閉眼與打哈欠，並以畫面標示及 I²S 音訊發出提醒。

APP 直接使用板上相機、顯示器、IMU、觸控與音訊；DMS 偵測功能不依賴 ESP32、雲端或外部 Wi-Fi。啟用串流時，K230 會建立自己的 Wi-Fi 熱點，並將含 DMS 標記的最終畫面提供給 RTSP 用戶端與同熱點內的 HTTP 瀏覽器。

此 APP 是輔助提醒功能，不是安全認證系統。首次上車、換駕駛、鏡頭位置或光線變動後，均須重新確認校正及實際提醒行為。

## 環境說明

### 支援環境與部署

- 映像檔基準：`2026-7-31_V1.1.0_CyberCAM_linux-6.6.36_debian13_server.img`。
- 板端路徑：`/data/app/driver-dms`；入口為 `run.sh`。
- USB 偵錯：使用 CyberCAM `SERIAL-A CH342`，鮑率 `115200`；Windows COM 編號依電腦而變。
- 安裝：以 USB 開啟裝置的 `data/app`，完整複製 `driver-dms` 資料夾後安全退出，在 CyberCAM GUI 點選「駕駛監控 DMS」。

不要同時由 GUI 與終端啟動 DMS，否則會爭用相機與顯示器。更新前先停止目前 APP：

```sh
pid="$(cat /run/driver-dms.pid 2>/dev/null || true)"
if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
    kill -TERM "$pid"
    for _ in $(seq 1 20); do
        kill -0 "$pid" 2>/dev/null || break
        sleep 0.25
    done
fi
```

### 本機熱點與串流

啟動後 K230 以 NetworkManager 建立本機熱點 `CyberCAM-DMS`，預設位址為 `10.42.0.1`。熱點密碼僅由裝置上的 `/etc/driver-dms/ap.env` 提供，檔案權限必須為 `0600`；不得寫入程式碼、`settings.json`、日誌或 Git。

```sh
# 僅由裝置管理者建立；至少八字元。
install -d -m 700 /etc/driver-dms
umask 077
printf '%s\n' 'DMS_AP_PASSWORD=<WPA 密碼>' > /etc/driver-dms/ap.env
chmod 600 /etc/driver-dms/ap.env
```

可選擇在同一檔案設定 `DMS_AP_SSID` 覆寫 SSID。串流僅繫結在 K230 AP 位址，不公開至外部 Wi-Fi：

- HTTP：`http://10.42.0.1:8888/dms/`
- RTSP：`rtsp://10.42.0.1:8554/dms`

HTTP 使用硬體 H.264 與 MPEG-TS HLS，適合主流瀏覽器；會有數秒延遲。H.265 保留給 VLC、ffplay 或 NVR 的 RTSP 使用，主流瀏覽器通常無法解碼 H.265 HLS。RTSP 沒有額外應用層驗證，應保護 AP 密碼並限制可信裝置連線。

### 安全更新流程

上傳 Python 檔時使用 `.new` 暫存檔，先在裝置編譯，通過才原子切換；完成後只重啟一次並查看日誌：

```sh
cd /data/app/driver-dms
cp -p rtsp_stream.py /data/driver-dms-backups/rtsp_stream.py
python3 -m py_compile rtsp_stream.py.new
mv -f rtsp_stream.py.new rtsp_stream.py
nohup bash run.sh >/dev/null 2>&1 &
tail -n 100 logs/driver-dms.log
```

## 版本更新紀錄

### 2026-12-17（0.1.20）：ESP32 藍牙震動手環

- K230 以板載藍牙（BlueZ `hci0`，`python3-bleak`）作為 BLE 中心端，自動搜尋並連線 `CyberCAM-DMS-Band`（服務 `6e400001-…`），斷線自動重連；藍牙失敗不影響偵測。
- 疲勞事件寫入 `6e400002-…` 第一個位元組：`1` 提醒（短-短-短）、`2` 危險（三組急促四連震加高音，危險狀態期間每 3 秒重送）、`0` 恢復清醒時停止、`9` 測試。
- `settings.json` 新增 `ble_band` 區塊（`enabled`、`name`、`address`、`danger_repeat_sec`）；畫面右下顯示 `BAND ON／SEARCH`。
- ESP32-C3 韌體在 `esp32/dms_vibration_band/`：馬達 GPIO3、無源蜂鳴器 GPIO4，Arduino-ESP32 core 4.x。特徵值權限須與屬性一致（只寫入時用 `BLEPermission::WriteOpen`），否則特徵值會被拒絕註冊。
- 板端需先安裝：`sudo apt-get install -y python3-bleak`；單獨測試：`sudo python3 ble_band.py --level 2`。

### 2026-10-12：本機 AP、瀏覽器串流與編碼器修正

- 改由 K230 自行建立 Wi-Fi 熱點，不再依賴外部 Wi-Fi。
- RTSP 設定頁第一列為 HTTP 網址、第二列為 RTSP 網址，文字加大兩級。
- MediaMTX 動態繫結 AP 位址並提供 HLS HTTP 播放頁。
- 瀏覽器預設改用硬體 H.264；HLS 使用 MPEG-TS，避開部分手機對 Low-Latency fMP4 顯示黑畫面。
- 移除 K230 V4L2 編碼器不保證支援的 H.264 Profile／Level 強制參數；FFmpeg 啟動後額外確認行程存活，避免編碼器立即退出時誤報「RTSP 已啟動」。
- 熱點建立移至 `Display.init()` 前，避開 WalnutPi 原生 worker 已啟動後建立子程序可能造成的 segmentation fault。

### 既有版本重點

- 0.1.18：加入未翻轉／倒向人臉的補救偵測，保持 640×480 輸入、等比例補邊與座標反算；八種實體姿態仍須真人實測。
- 0.1.17：建立螢幕前翻與裝置四方向的八姿態回歸基準，保護已通過的前翻顯示與偵測流程。
- 0.1.9：以 `/run/driver-dms.lock` 與 PID 檔保障單一實例，交接時釋放相機、顯示、觸控與音訊。
- 0.1.8：移除運行中硬體鏡像切換並加入方向穩定判定；`run.sh` 將輸出輪替寫入 `logs/driver-dms.log`。
- 0.1.3：改用 I²S 合成警示旋律，ALSA 不可用時才回退 GPIO 蜂鳴器。

## 程式碼文件結構

```text
driver-dms/
├── README.md              本文件
├── main.py                APP 生命週期、UI、相機與 DMS 整合
├── dms_core.py            閉眼、打哈欠與事件狀態邏輯
├── detection.py           RetinaFace 偵測與方向補救
├── landmark.py            106 點模型推論與座標處理
├── orientation.py         IMU／顯示方向轉換
├── rtsp_setup.py          串流設定觸控頁
├── rtsp_stream.py         FFmpeg 硬體編碼與 MediaMTX 串流
├── k230_hotspot.py        NetworkManager 本機 AP 管理
├── audio_alert.py         I²S 警示音
├── touch_input.py         觸控輸入
├── run.sh                 單一實例、環境載入與結構化日誌
├── settings.json          非機密 DMS／串流偏好設定
├── face_detection_320.kmodel
├── face_landmark.kmodel
└── prior_data_320.bin
```

模型來源：`face_detection_320.kmodel` 與 `prior_data_320.bin` 來自映像檔 `face-det` APP；`face_landmark.kmodel` 來自 Kendryte K230 SDK 的 face landmark 範例。兩者均使用映像檔 `walnutpi_kpu` 的 nncase 2.11 runtime，避免混用 runtime 造成 `TensorDesc is already registered`。

## 功能列表

- RetinaFace 人臉框與 106 點眼睛／內外嘴唇輪廓。
- 以啟動前 25 個有效影格校正 Eye／Mouth，支援手動閾值。
- 正常、提醒、危險、無人臉狀態；無人臉時暫停事件計時。
- I²S 黃色與紅色警示旋律、靜音按鈕、相機手動開關與無人臉自動休眠。
- K230 溫度、IMU 方向穩定、螢幕前翻軟體鏡像及八姿態偵測補救。
- 最終合成畫面的 RTSP、同熱點 HTTP HLS 瀏覽器播放、K230 本機 AP。
- 相機或串流初始化失敗時保留 UI 並回報簡短診斷，不向 UI 顯示堆疊或內部路徑。

## 介面說明

APP 先顯示串流設定頁，只初始化顯示與觸控。第一列顯示 HTTP 位址，第二列顯示 RTSP 位址；確認設定後按右下角「SAVE & CONTINUE」才開啟相機、KPU 與音訊。

正式 DMS 畫面顯示人臉框、106 點、Eye／Mouth／FPS、溫度與監測狀態。綠色為正常、黃色為提醒、紅色為危險、白色為校正；沒有可靠人臉時不繪製點位且暫停監測。右上角提供相機與音量控制，紅色斜線代表相機已關閉。

`settings.json` 的 `alert_volume` 範圍為 0～100，預設 73；`eye_threshold` 與 `mouth_threshold` 預設 `null` 時使用啟動校正。串流可設定啟用、H.264／H.265、640×480、FPS、碼率與 session；所有輸入均會在載入時限制合理範圍。

## 其他開發重點

### 方向與偵測回歸

QMA6100P 位於可翻轉螢幕內，`direction.get_lcd()` 僅能代表 UI 方向，不能直接視為相機本體方向。每個影格應依序：穩定方向、取得 640×480 原始影格、套用既有前翻鏡像、執行 RetinaFace 與必要的轉正補救、將臉框／關鍵點保持在同一幾何座標、計算 DMS 狀態、在最終顯示座標繪製 UI、最後送入 Display。

八姿態測試須記錄螢幕前翻、裝置角度、IMU、相機與 UI 正向性、臉框／點位穩定度、Eye／Mouth、FPS、溫度、畫面雜湊及 traceback。不得以單張截圖、無人畫面或螢幕上的人臉照片宣稱真人回歸通過。

### 診斷與驗證

日誌位於 `/data/app/driver-dms/logs/driver-dms.log`，超過 1 MiB 會輪替為 `.log.1`：

```sh
tail -n 100 /data/app/driver-dms/logs/driver-dms.log
ps -eo pid,ppid,stat,cmd | grep -E '[p]ython3 -u main.py|[f]fmpeg|[m]ediamtx'
ss -ltnp | grep -E ':(8554|8888)'
```

RTSP 成功的最低條件是 MediaMTX 監聽 `8554`、FFmpeg 行程持續存在，且日誌出現 `DMS RTSP started`。HTTP 還需確認 `http://10.42.0.1:8888/dms/index.m3u8` 有回應，再用實際手機瀏覽器檢查畫面。串流失敗時 DMS 必須持續運行；不要以軟體編碼取代硬體編碼。

本機基本驗證：

```sh
python -m py_compile app/ai-vision/driver-dms/main.py app/ai-vision/driver-dms/rtsp_setup.py app/ai-vision/driver-dms/rtsp_stream.py app/ai-vision/driver-dms/k230_hotspot.py
python -m unittest tests.test_rtsp_stream -v
```

板端更新後需再次確認只有一個 `main.py`、沒有 traceback、相機可釋放後重開，並分別以 VLC／ffplay 測試 RTSP、以手機瀏覽器測試 HTTP HLS。
