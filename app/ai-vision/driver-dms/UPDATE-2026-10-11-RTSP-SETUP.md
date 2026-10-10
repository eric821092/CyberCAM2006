# 2026-10-11 RTSP 設定頁與相機啟動修正

## 本次變更

- RTSP 設定值區塊改為置中、約螢幕寬度 80%，並提高標題、欄位名稱與值的字級。
- `SAVE & CONTINUE` 移至右下；可見按鈕為右側區塊，觸控命中範圍額外向外擴大，降低誤觸失敗機率。
- 儲存後首次開啟 `/dev/video7` 若暫時忙碌，主程式不再以非零狀態結束。改為顯示 `CAMERA OFF`，使用者可點擊相機按鈕重試。
- 診斷日誌只記錄例外型別，不把底層路徑或堆疊內容顯示到 UI。

## 已確認根因

`logs/driver-dms.log` 顯示儲存設定後進入正式模式時，`/dev/video7` 連續 6 次開啟失敗並拋出 `RuntimeError`。官方 `app-launcher` 會把非零結束視為 APP 已退出並重新拉起，因此表現為閃退、重複運行；不是 `settings.json` 寫入失敗。

## 後續每次更新的必要流程

1. 先確認目前 DMS 是否正在執行：

   ```sh
   ps -ef | grep -E '[m]ain.py|[d]river-dms'
   cat /run/driver-dms.pid 2>/dev/null || true
   ```

2. 若 PID 檔指向仍存活的 DMS，先正常停止，等待程序退出並確認相機已釋放：

   ```sh
   pid="$(cat /run/driver-dms.pid 2>/dev/null || true)"
   if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
       kill -TERM "$pid"
       for _ in $(seq 1 20); do
           kill -0 "$pid" 2>/dev/null || break
           sleep 0.25
       done
   fi
   ps -ef | grep -E '[m]ain.py|[d]river-dms'
   ```

3. 上傳完成後，先在板端執行語法檢查，再由 CyberCAM GUI 啟動一次：

   ```sh
   cd /data/app/driver-dms
   python3 -m py_compile main.py rtsp_setup.py rtsp_stream.py
   ```

4. 在 GUI 依序檢查設定頁版面、右下儲存按鈕、儲存後正式畫面與 RTSP；最後確認只有一個 `main.py`，並檢查日誌沒有 traceback：

   ```sh
   ps -ef | grep -E '[m]ain.py|[d]river-dms'
   tail -n 100 /data/app/driver-dms/logs/driver-dms.log
   ```

不得在 GUI 已啟動 DMS 時直接再以終端執行 `python3 main.py`，否則兩個程序會爭用相機與顯示器。

## 本機驗證

已通過：

```text
python -m py_compile app/ai-vision/driver-dms/main.py app/ai-vision/driver-dms/rtsp_setup.py app/ai-vision/driver-dms/rtsp_stream.py
python -m unittest tests/test_rtsp_stream.py tests/test_orientation.py tests/test_dms_core.py

Ran 15 tests ... OK (skipped=1)
```

跳過項目為僅能在具備 OpenCV 的 K230 板端執行的 RTSP 直式畫面 letterbox 測試。
