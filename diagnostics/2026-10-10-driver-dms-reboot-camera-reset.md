# Driver DMS 閃退／重啟調查與防復發修正

## 現象

2026-10-10 使用者回報 DMS 再次閃退。重新連接 COM8 時板子已回到登入畫面，登入後 uptime 約 1 分鐘，原本位於 `/tmp` 的 0.1.7 執行紀錄已因重開機消失。這次不是可直接取得 Python traceback 的一般退出。

## 板端證據

- `journalctl --list-boots` 顯示新的 boot。
- 上一個 boot 沒有 OOM、kernel panic 或正常 shutdown 記錄；系統沒有 `/sys/fs/pstore` 可保存 panic。
- 上一個 boot 的 journal 顯示 DMS 方向於 `0/1/2/3` 間快速切換。
- 每次方向改變附近都出現 `vvcam_mipi_release`、`vvcam_isp_release`、ISP／CSI／sensor reset、大量 CMA buffer 釋放與重新配置，隨後再次 open `/dev/video7`。
- 同一 boot 曾記錄 `RuntimeError: v4l_cam_open failed: cannot open /dev/7`。
- 截圖前的 SoC 溫度為 72.789 °C，沒有 thermal shutdown 或 OOM 證據。

## 根因判定

直接原因無 panic dump，因此不能宣稱已取得核心崩潰堆疊。現有時間序列最強的異常是：舊版在每次 IMU 方向改變時呼叫 `cap.set_hmirror()`，CyberCAM V4L2 實作會因此關閉並重開整條 ISP／MIPI 相機管線。螢幕前翻途中 IMU 會短暫經過多個方向，造成短時間內連續 release、reset、CMA 配置與 open，導致相機 open 失敗，並提高驅動不穩定風險。

## 0.1.8 修正

1. 運行中不再呼叫硬體 `set_hmirror()`。
2. 螢幕前翻方向 `2` 維持 640×480 推論座標，以軟體水平鏡像處理自拍視角。
3. 方向 `1/3` 只旋轉完成繪製後的顯示畫面。
4. IMU 新方向必須連續穩定 0.75 秒才套用，忽略前翻途中短暫方向。
5. `run.sh` 將輸出持久保存至 `/data/app/driver-dms/logs/driver-dms.log`，1 MiB 輪替一次。
6. 啟用 Python `faulthandler`，native fault 也會寫入同一紀錄。

## 後續判定標準

- 旋轉或前翻螢幕時，journal 不應再因方向切換出現相機 release/open 與 CMA 重新配置。
- 手動關閉／開啟相機時只允許各出現一次正常 release/open。
- APP 退出後先讀取持久 log；若整機重啟，再讀取上一個 boot 的 kernel journal。

## 0.1.8 板端驗證

- 板端 `bash -n`、Python 編譯與方向穩定器測試通過。
- 板端原始碼確認沒有 `set_hmirror`。
- 前翻方向 `2` 的實機截圖已保存為 [2026-10-10-driver-dms-0.1.8-front-flipped.png](2026-10-10-driver-dms-0.1.8-front-flipped.png)。
- kernel journal 只出現啟動時一次正常 ISP／MIPI open、reset 與 CMA 配置；持續運行與截圖期間沒有 release/open 循環。
- `logs/driver-dms.log` 已保存啟動過程，沒有 traceback、native fault 或非零退出紀錄。

## 0.1.8 再次點選 APP 的閃退

持久 log 在 00:20:45 與 00:20:57 捕捉到完整 traceback。原本由終端 `nohup` 啟動的 PID 2371 仍正常運行並占用 `/dev/video7`；官方主畫面再次啟動第二份 DMS 時，第二份在 `Sensor.Sensor(640, 480)` 收到 `VIDIOC_S_FMT ... Device or resource busy`，最後以 `RuntimeError: v4l_cam_open failed: cannot open /dev/7` 和狀態 1 退出。這是重複實例造成的新視窗閃退，原本 DMS 並未崩潰。

0.1.9 以 `flock`、PID 檔與 SIGTERM 交接防止重複實例。新啟動要求舊 DMS 透過既有 `finally` 正常釋放硬體，最多等待 10 秒取得鎖；取得鎖後才初始化 Display 與相機。相機 open 同時加入短暫 busy 重試，以涵蓋驅動釋放延遲。

板端重複啟動驗證成功：持久 log 記錄 `handoff old_pid=4008` 與 `handoff old_pid=4098`，每次舊行程均以 SIGTERM 狀態 143 結束，下一個行程都成功開啟 `/dev/video7`。最後只有一個 DMS 主程式，沒有新的 busy traceback。
