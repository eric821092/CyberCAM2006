# DMS 螢幕 RTSP 串流

## 行為與限制

App 啟動後先顯示觸控式 RTSP 設定頁；此時只初始化顯示與觸控，尚未開啟相機、KPU 模型或音訊。按下「SAVE & CONTINUE」才進入 DMS。

啟用後使用 K230 的 display writeback（WBC）擷取最終合成畫面。因此 RTSP 畫面包含相機影像、DMS 框線與 106 點、告警、溫度、靜音/相機按鈕與串流狀態，而不是未標記的原始鏡頭。

目前使用的官方 `libs.WBCRtsp` 實作將 RTSP endpoint 固定為：

```
rtsp://<CyberCAM Wi-Fi IP>:8554/test
```

請用 VLC、ffplay 或 NVR 開啟此 RTSP URL。一般瀏覽器不原生播放 RTSP；若需求是以 HTTP/HTTPS 網址在瀏覽器播放，需另行部署受驗證保護的 RTSP-to-HLS/WebRTC gateway，不能把 RTSP URL 誤稱為網頁。

設定頁可保存啟用、H.265/H.264、解析度請求、FPS、碼率與畫面內 URL 預覽。實際編碼參數只有在裝置的 `multimedia` 與 `libs.WBCRtsp` runtime 成功載入並啟動後才算可用；失敗時 DMS 照常運作，畫面與日誌會顯示 `RTSP unavailable: <例外類型>: <原因>`。不會以軟體編碼取代硬體編碼。

官方 WBC worker 在獨立執行緒使用有限等待的 writeback dump，DMS 主迴圈不會等待網路客戶端。用戶端斷線或 Wi-Fi 暫斷時，主迴圈持續運作；每兩秒更新本機 IP 與狀態，連線恢復後可重新以顯示的 URL 連接。

## 實機驗證

1. 將 `driver-dms` 部署到 CyberCAM，點開 App。
2. 在設定頁確認 Wi-Fi IP，開啟串流，先選 H.265，按「SAVE & CONTINUE」。
3. 應在 App 畫面看見 `rtsp://<IP>:8554/test`；主機執行 `ffplay -rtsp_transport tcp rtsp://<IP>:8554/test`。
4. 比對本機螢幕與 RTSP 畫面，旋轉螢幕、觸發告警、切換靜音與關閉/重開相機，確認畫面內容一致。
5. 若日誌顯示硬體 H.265 不可用，回到設定頁改選 H.264 後重新開啟 App；只有畫面顯示 `hardware encoder active` 才算成功。
6. 關閉播放器、關閉再開啟 Wi-Fi、重新開啟 App，確認 DMS 不中斷且可重新連線。

不要把 Wi-Fi 密碼寫入 `settings.json`、日誌或版本控制。網路為不受信任環境時，應以防火牆限制 TCP/8554 的來源；原生 RTSP 沒有內建的強驗證保證。
