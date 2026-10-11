# 2026-10-12 K230 本地 RTSP 熱點部署說明

## 變更

- DMS 啟動時透過 K230 Linux 的 NetworkManager 建立本地 Wi-Fi 熱點，RTSP 不再依賴外部路由器。
- RTSP Setup 第一列顯示可直接以瀏覽器開啟的 `http://<K230-AP-IP>:8888/dms/`，第二列保留 `rtsp://<K230-AP-IP>:8554/dms`；欄位文字放大兩級。
- AP 的 IP 直接傳遞給 RTSP publisher 與 Setup UI，避免沒有外部路由時的 UDP 對外 IP 探測失敗。
- 熱點密碼只由 K230 的 `/etc/driver-dms/ap.env` 提供；程式碼、`settings.json`、日誌與 Git 不保存密碼。

## 裝置端設定

`run.sh` 會讀取 `/etc/driver-dms/ap.env`。此檔案必須由裝置管理者建立並設為 `0600`，至少包含：

```sh
DMS_AP_PASSWORD=<WPA 密碼，至少 8 字元>
```

可選擇增加 `DMS_AP_SSID=CyberCAM-DMS`。權限不符合時，啟動器會拒絕讀取，以防止密碼外洩。

## 更新程序

1. 透過 K230 USB COM7 終端取得 `/run/driver-dms.pid`，以 `kill -TERM` 關閉 DMS，確認程序結束。
2. 先備份 `/data/app/driver-dms` 的既有檔案，將更新檔上傳為 `.new`。
3. 在裝置執行 `python3 -m py_compile main.py rtsp_setup.py rtsp_stream.py k230_hotspot.py` 後，才以原子重新命名啟用。
4. 由 launcher 重新啟動後，確認 AP、設定頁第一列 URL、RTSP 串流，以及 `logs/driver-dms.log` 沒有 traceback。

## 本次 USB 部署結果

- 已先以 `SIGTERM` 關閉既有 DMS，並備份原本的 Python 與啟動器檔案至 `/data/driver-dms-backups/20261012-local-ap`。
- 已於 K230 執行 Python 編譯與 `bash -n` 驗證，再原子替換更新檔。
- 先前以 `libs.Network` 載入 AP 的作法會在 CyberCAM CPython 觸發 segmentation fault，已改用裝置已驗證具備 AP capability 的 NetworkManager。
- 重啟後 DMS PID 已建立，日誌確認 `DMS local AP ready: CyberCAM-DMS (10.42.0.1)`。
- 修正舊版 MediaMTX 綁定 `192.168.1.151:8554` 而無法在 AP 模式啟動的問題；DMS 現在依 AP 位址動態產生設定，並啟用 `http://<K230-AP-IP>:8888/dms/` HLS 瀏覽器播放頁。
- HTTP 瀏覽器串流預設改用 K230 硬體 H.264 編碼；H.265 HLS 在主流瀏覽器無法解碼，會造成播放器載入但畫面全黑。
- 裝置既有串流設定已切換為 H.264。按下 `SAVE & CONTINUE` 後，應以 HLS 清單的 `CODECS="avc1..."` 與瀏覽器實際畫面驗證；H.265 僅保留給不需要瀏覽器播放的 RTSP 用途。
- NetworkManager AP 初始化已移到 `Display.init()` 前，避免 WalnutPi 原生 worker 已啟動後再建立子程序所造成的 segmentation fault。
