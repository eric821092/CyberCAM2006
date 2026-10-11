# DMS 螢幕 RTSP 串流

## 行為與限制

App 啟動後先顯示觸控式 RTSP 設定頁；此時只初始化顯示與觸控，尚未開啟相機、KPU 模型或音訊。按下「SAVE & CONTINUE」才進入 DMS。

啟用後使用 K230 的 display writeback（WBC）擷取最終合成畫面。因此 RTSP 畫面包含相機影像、DMS 框線與 106 點、告警、溫度、靜音/相機按鈕與串流狀態，而不是未標記的原始鏡頭。

目前使用的官方 `libs.WBCRtsp` 實作將 RTSP endpoint 固定為：

```
rtsp://<K230 AP IP>:8554/dms
```

App 啟動時會建立 K230 自己的 `CyberCAM-DMS` Wi-Fi 熱點；請先讓觀看裝置連上此熱點。設定頁第一列是瀏覽器 HTTP URL，第二列是供 VLC、ffplay 或 NVR 使用的 RTSP URL。串流不再依賴外部 Wi-Fi 或網際網路。

MediaMTX 同時提供本地 HLS 瀏覽器播放器；在同一個熱點內開啟：

```
http://<K230 AP IP>:8888/dms/
```

例如預設 AP 位址是 `10.42.0.1` 時，網址為 `http://10.42.0.1:8888/dms/`。HLS 會比 RTSP 多出數秒延遲；服務只綁定 K230 AP 位址，不公開到外部 Wi-Fi。

設定頁可保存啟用、H.264/H.265、解析度請求、FPS、碼率與畫面內 URL 預覽。HTTP 瀏覽器播放預設使用 H.264，因為主流 Android 與 Chrome 瀏覽器通常不能解碼 H.265 HLS；若只需 RTSP 可改選 H.265。實際編碼參數只有在裝置硬體編碼器成功啟動後才算可用；失敗時 DMS 照常運作，畫面與日誌會顯示 `RTSP unavailable: <例外類型>: <原因>`。不會以軟體編碼取代硬體編碼。

官方 WBC worker 在獨立執行緒使用有限等待的 writeback dump，DMS 主迴圈不會等待網路客戶端。用戶端斷線或 Wi-Fi 暫斷時，主迴圈持續運作；每兩秒更新本機 IP 與狀態，連線恢復後可重新以顯示的 URL 連接。

## 實機驗證

1. 將 `driver-dms` 部署到 CyberCAM，點開 App。
2. 在設定頁確認 Wi-Fi IP，開啟串流並保留 H.264，按「SAVE & CONTINUE」。
3. 應在 App 畫面看見 `rtsp://<IP>:8554/test`；主機執行 `ffplay -rtsp_transport tcp rtsp://<IP>:8554/test`。
4. 比對本機螢幕與 RTSP 畫面，旋轉螢幕、觸發告警、切換靜音與關閉/重開相機，確認畫面內容一致。
5. 若只使用 RTSP 且需要 H.265，可回到設定頁改選 H.265 後重新開啟 App；HTTP 瀏覽器播放則維持 H.264。只有畫面顯示 `hardware encoder active` 才算成功。
6. 關閉播放器、關閉再開啟 Wi-Fi、重新開啟 App，確認 DMS 不中斷且可重新連線。

啟動前必須以啟動環境設定至少 8 字元的 `DMS_AP_PASSWORD`；可選擇設定 `DMS_AP_SSID` 覆寫預設 SSID。以 `run.sh` 啟動時，可建立權限為 `0600` 的 `/etc/driver-dms/ap.env`，內容只有 `DMS_AP_PASSWORD=...`（可選 `DMS_AP_SSID=...`）；啟動器會拒絕群組或其他使用者可讀的檔案。不要把 Wi-Fi 密碼寫入 `settings.json`、日誌或版本控制。原生 RTSP 沒有內建的強驗證保證，AP 密碼應妥善保護且定期更換。
