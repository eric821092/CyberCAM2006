# CyberCAM 駕駛監控 DMS

螢幕翻轉、裝置四方向、影像／偵測座標與八姿態回歸測試規格，請參閱 [ORIENTATION-AND-DETECTION.md](ORIENTATION-AND-DETECTION.md)。

0.1.18 加入未翻轉姿態的自動偵測補救：保留原本成功的偵測與顯示流程；漏偵測或低信心時，將人臉影像轉正、等比例補邊至 640×480 推論，再將臉框與五點還原到原座標。水平方向也比較半圈推論，對高信心的倒向誤判需三次確認後才切換。補救成功後持續使用該旋轉，避免每張在兩種推論座標間切換。已前翻的鏡像、顯示、UI、觸控及既有偵測門檻保留。八種實體姿態的連續真人測試仍待完成。

本 APP 在 CyberCAM Debian 映像檔上**獨立**運行。板上鏡頭取像；映像檔內的 RetinaFace KPU 模型先找臉，Kendryte 的 `face_landmark.kmodel` 再推論 106 點。從眼睛及嘴巴輪廓計算比例，連續閉眼或打哈欠時在螢幕顯示提醒，並透過板載 I²S 音訊播放合成警示旋律。不需 ESP32、Mac、雲端或網路。

畫面會顯示用於 DMS 判斷的左右眼、外嘴唇及內嘴唇點位與輪廓。正常狀態為綠色、提醒為黃色、危險為紅色；啟動校正期間為白色。未偵測到可靠人臉時不顯示點位，並暫停事件計時。

## 安裝到你指定的官方映像檔

1. 使用 `2026-7-31_V1.1.0_CyberCAM_linux-6.6.36_debian13_server.img` 啟動 CyberCAM。
2. 依[官方自訂 APP 教學](https://wiki.01studio.cc/docs/cybercam/os_software/custom_app/)以 USB 連到電腦，打開 CyberCAM 媒體磁碟的 `data/app`。將整個 `driver-dms` 資料夾複製進去。完成後，板上的絕對路徑須為 `/data/app/driver-dms/run.sh`，同層有 `main.py`、`app.txt`、三個模型／anchors 檔。
3. 安全退出 USB 磁碟，回到 CyberCAM GUI。若尚未出現「駕駛監控 DMS」，重新啟動 CyberCAM。點選圖示運行。
4. 前 25 個有效影格請面向鏡頭、睜眼、閉嘴；螢幕顯示「正常監測中」後才開始警示。先用閉眼、張嘴、離開鏡頭三種情境測試。沒有臉時應顯示暫停監測且不響。

## 終端診斷與執行紀錄

CyberCAM 的 Linux 偵錯終端是 `SERIAL-A CH342`，鮑率 `115200`。本次在 Windows 顯示為 `COM8`，連接埠編號會因電腦而不同。普通帳號與密碼都是 `pi`。

GUI 點擊 APP 時，系統實際執行：

```text
/usr/lib/walnutpi/cybercam/app-launcher cd /data/app/driver-dms && sed -i 's/?$//' run.sh && bash run.sh
```

此啟動器將 APP 的標準輸出與錯誤輸出接到內部 socket，沒有寫入 `journalctl`，`driver-dms` 資料夾也不會自動產生 `.log`。因此 GUI 閃退後，通常無法從板上找回先前的 traceback。

要保留完整紀錄，先退出 GUI 中正在運行的 DMS，接著在板上終端執行：

```sh
cd /data/app/driver-dms
python3 -u main.py 2>&1 | tee ~/driver-dms.log
```

以 `Ctrl+C` 結束。紀錄位於 `/home/pi/driver-dms.log`，可用以下指令查看：

```sh
cat ~/driver-dms.log
```

只查看最後 100 行：

```sh
tail -n 100 ~/driver-dms.log
```

確認 GUI 是否仍在執行 DMS：

```sh
ps -ef | grep -E '[m]ain.py|[d]river-dms'
```

若要直接看錯誤而不存檔，也可執行 `cd /data/app/driver-dms && python3 -u main.py`。不要同時從 GUI 與終端啟動，否則兩個行程會爭用相機與顯示器。

## 設定

編輯 `settings.json` 後重新點選 APP。閉眼提醒／嚴重警示為 1.5／3 秒；打哈欠為 1／2.5 秒。`alert_volume` 為 I²S 警示音量，範圍 0～100，預設 73。`eye_threshold` 和 `mouth_threshold` 預設 `null`，啟動時以正常睜眼、閉嘴的前 25 個有效影格估計。車內光線、鏡頭角度或眼鏡使判斷不準時，觀察畫面底部的 Eye、Mouth 數值，再填入明確閾值。眼睛低於閾值視為閉眼；嘴巴高於閾值視為張嘴。這些數值和 MediaPipe 468 點的閾值不可互用。

右上角音量按鈕可切換警示音。0.1.6 將按鈕左右加寬，並把實際觸控區向左右與上下擴大；點擊後圖示變為靜音，再點一次恢復聲音。音量鍵左側的相機按鈕可手動關閉或重新開啟相機；紅色斜線代表相機已關閉。

連續 3 分鐘沒有偵測到人臉時，畫面會顯示 5 秒關閉倒數。倒數期間重新偵測到人臉會立即取消；倒數結束後會釋放相機以減少發熱，觸控與顯示仍會繼續運作。點擊相機按鈕即可重新開啟。可由 `settings.json` 的 `camera_idle_sec` 與 `camera_shutdown_countdown_sec` 調整 180 秒及 5 秒預設值。

螢幕前翻時 IMU 方向值為 `2`。此姿態不代表相機本體旋轉 180°：DMS 保持原始 640×480 推論座標，只對影像做軟體水平鏡像。方向 `1/3` 只旋轉已完成點位及文字繪製的顯示畫面。IMU 新方向需穩定 0.75 秒才套用，避免前翻途中經過的方向值反覆切換。

## 警示旋律與喇叭測試

0.1.3 不再以 GPIO47 長短脈衝作主要警示。`audio_alert.py` 以 MIDI 音符編號合成 48 kHz、16-bit、雙聲道 WAV，再由 K230 的 `hw:0,0` I²S 音訊裝置非阻塞播放。黃色提醒使用 C5、E5、G5 上行三音；紅色危險使用較急促的 A5、C6、E6 音型。若板上沒有 `aplay`，才回退到 GPIO 蜂鳴器。

離開 DMS APP 後可在板上終端單獨試聽兩種旋律：

```sh
cd /data/app/driver-dms
python3 audio_alert.py --volume 73
```

只試黃色或紅色警示可分別加上 `--level 1` 或 `--level 2`。測試結束後程式會恢復測試前的 PCM 音量。

啟動校正不是安全認證。第一次上車、換駕駛、改變鏡頭位置或夜間光源時，需重新測試。此 APP 只提供輔助提醒。

## 檔案來源與相容性

- `face_landmark.kmodel`：Kendryte 官方 `kmodel_v2.10.0.tgz` 的 `kmodel/ai_poc/kmodel/face_landmark.kmodel`；與人臉偵測共用映像檔內 `walnutpi_kpu` 的 nncase 2.11 runtime。已在板上確認此模型可由 2.11 runtime 載入。
- `face_detection_320.kmodel`、`prior_data_320.bin`：直接取自本專案所附官方映像檔 `/data/app/face-det/`；使用該映像檔既有的 `FACE_DETECT` 與 nncase 2.11 runtime。
- 106 點索引、仿射座標還原：參考 [Kendryte face_landmark 原始碼](https://github.com/kendryte/k230_sdk/tree/main/src/reference/ai_poc/face_landmark)。
- APP 入口規範：參考 [CyberCAM-Apps](https://github.com/01studio-lab/CyberCAM-Apps) 的 `app.txt`、`run.sh`、`/data/app` 結構。

`face_landmark.kmodel` 沒有包含在你給的映像檔中；本資料夾已提供檔案。完整實機通過的判準：GUI 可點擊、相機畫面持續顯示、Eye／Mouth 數值隨動作變化、提醒／嚴重警示時間正確、I²S 警示旋律播放、離開鏡頭時不響、退出後其他相機 APP 可再運行。

0.1.1 修正：0.1.0 在同一個 Python 行程匯入 nncase 2.11 與 2.10 時，會以 `TensorDesc is already registered` 閃退。新版讓兩個模型共用 2.11 runtime；已在板上實測模型載入、106 點推論和主程式啟動。若後續仍閃退，在板上終端執行 `cd /data/app/driver-dms && python3 -u main.py` 可直接看到 traceback。

0.1.2 顯示：畫面加入左右眼與內外嘴唇辨識點位和輪廓，並依 DMS 狀態顯示綠、黃、紅三色；人臉框同步使用相同狀態顏色。

0.1.3 音訊：以 MIDI 音高即時合成兩種警示旋律，改由 K230 I²S 音訊輸出，預設音量 73%；播放不阻塞相機迴圈，APP 結束時恢復原 PCM 音量，ALSA 不可用時保留 GPIO 備援。

0.1.4 修正：GUI 啟動器以受限 root 行程執行，若終端的 pi 帳號曾先建立 `/tmp/driver-dms-alert-1.wav`，GUI 無法覆寫而以 `PermissionError` 閃退。新版依執行 UID 產生不同暫存檔名，避免 GUI 與終端測試互相衝突。

0.1.5 旋轉與靜音：運行中每 0.25 秒讀取 IMU 的 `0/1/2/3` 四方向，先將相機影像旋轉成正向，再以同一影像進行人臉偵測、106 點推論、眼嘴比例計算及畫面繪製。方向改變時同步更新 Display 並重設尚未完成的警示計時。右上角新增約 48～58 像素的觸控喇叭按鈕；點擊後圖示切換成紅色靜音叉號、立即停止正在播放的旋律，再次點擊恢復後續警示音。觸控來源為 `/dev/input/event0` 的 `cts128`，原始 480×640 座標會依目前畫面方向轉換。

0.1.6 修正：0.1.5 將螢幕 IMU 方向錯誤套用到相機推論影像，導致螢幕上翻時重複旋轉並使偵測異常。新版恢復上一版方向 0／2 的原始 640×480 推論流程及方向 2 的相機鏡像；方向 1／3 也先以原始影像完成偵測、106 點、狀態與文字繪製，只旋轉最後送往 Display 的合成畫面。靜音按鈕在最終顯示座標中繪製及判定。

0.1.7 相機休眠：連續 180 秒未偵測到人臉後顯示 5 秒倒數，若人臉重新出現便取消倒數；倒數結束後釋放相機。音量鍵左側新增相機開關，手動或自動關閉後均可點擊重新開啟。相機關閉期間以低更新率保留狀態畫面、旋轉、觸控、靜音與截圖功能。

0.1.8 穩定性修正：舊版在每次 IMU 方向改變時呼叫硬體 `set_hmirror()`，板端 journal 證實這會觸發 V4L2／ISP／MIPI release、reset、CMA 重新配置及 open；螢幕前翻途中方向快速跳動時會連續重設相機，曾出現 `v4l_cam_open failed: cannot open /dev/7`。新版完全移除運行中的硬體鏡像切換，以軟體水平鏡像處理前翻方向 `2`，並加入 0.75 秒方向穩定判定。`run.sh` 同時將 stdout、stderr、Python traceback 與 native fault 訊息持久寫入 `logs/driver-dms.log`，超過 1 MiB 時輪替為 `driver-dms.log.1`。

0.1.9 單一實例修正：官方主畫面只會管理由官方啟動器建立的 APP，不會終止從終端以 `nohup` 啟動的獨立行程。0.1.8 實機測試行程仍占用 `/dev/video7` 時，再從主畫面點擊 DMS 會使第二個行程以 `Device or resource busy` 退出。新版以 `/run/driver-dms.lock` 與 PID 檔保證單一實例；再次啟動時會通知舊行程正常執行 `finally`，釋放相機、Display、觸控及音訊，取得鎖後才啟動新行程。相機開啟另加入最多 6 次、每次間隔 0.5 秒的短暫 busy 重試。

0.1.10 直向旋轉修正：CyberCAM 的 `direction.get_lcd()` 方向值以順時針遞增，NumPy `rot90()` 的正值則為逆時針。舊版直接將方向值傳給 `rot90()`，使方向 `1` 與 `3` 的畫面各旋轉到相反方向而上下顛倒。新版明確使用反向角度：方向 `1` 順時針 90°、方向 `3` 逆時針 90°；方向 `0` 維持原始畫面，前翻方向 `2` 維持軟體水平鏡像。測試會比較實際像素排列，避免只有畫面尺寸正確卻方向顛倒再次發生。

0.1.11 即時溫度：相機按鈕左側顯示 K230 `canaan_thermal_zone` 的即時溫度，格式為 `xx.x °C`，每秒從 `/sys/class/thermal/thermal_zone0/temp` 更新一次。度數符號以圓形圖元繪製，避免 OpenCV Hershey 字型缺少 `°` 而顯示亂碼；讀取失敗時顯示 `--.- °C`，不影響 DMS 推論。

0.1.12 旋轉後 UI 修正：0.1.10 已修正方向 `1/3` 的相機旋轉方向，但狀態列與 Eye／Mouth／FPS 在旋轉前就畫入相機影格，因此直向畫面仍會側轉。新版先在原始相機座標完成人臉框與 FACE_LANDMARK 標記，旋轉合成影像後，才以最終顯示座標繪製狀態列、倒數、溫度、相機與音量按鈕。方向 `1/3` 的相機與全部 UI 因此能同時正向。

0.1.13 直向辨識修正：方向 `1/3` 若先對側轉的相機影像執行 RetinaFace 與 FACE_LANDMARK，最後才旋轉顯示，模型實際收到的仍是側躺人臉，會造成漏偵測或點位不準。新版只將方向 `1/3` 改成推論前轉正，臉框與 106 點直接使用同一張轉正影像的座標；方向 `0` 維持原始影像，方向 `2` 維持已驗證的軟體水平鏡像，不改動原本正確的流程。所有狀態 UI 仍在最後顯示座標中繪製。

0.1.14 水平人臉穩定性：實機方向 `2` 截圖確認相機與 UI 均正向、人物尺寸充足，但 RetinaFace 在 `0.6` 信心門檻偶爾回傳 `NO FACE`。新版只將方向 `0/2` 的人臉偵測門檻調整為 walnutpi `FACE_DETECT` 的官方預設 `0.5`；已正常的方向 `1/3` 保持 `0.6`，四方向的影像、FACE_LANDMARK 座標與 UI 轉換皆不變。

0.1.15 四方向偵測門檻：0.1.14 實機確認水平 `0/2` 恢復偵測，但垂直 `1/3` 仍會因 `0.6` 門檻顯示 `NO FACE`。新版將四方向統一使用 walnutpi `FACE_DETECT` 官方預設 `0.5`。已驗證的方向 `0/2` 與 `1/3` 影像轉正、前翻鏡像、FACE_LANDMARK 座標及 UI 繪製順序均不變。

0.1.16 恢復垂直 KPU 輸入：實機確認垂直偵測消失是 0.1.13 將方向 `1/3` 的 KPU 輸入從已驗證的 640×480 改為 480×640 所造成。新版撤回推論前旋轉：四方向皆維持 640×480 RetinaFace／FACE_LANDMARK 輸入，方向 `1/3` 在臉框與點位完成後才旋轉合成影像，UI 再以最終顯示座標繪製。方向 `0/2` 保留 0.1.14 已驗證的 `0.5` 門檻；方向 `1/3` 恢復原本可用的 `0.6`，不改動水平正反的正確行為。

0.1.17 八姿態座標修正：依「螢幕未前翻／已前翻 × 裝置 0°／90°／180°／270°」八項實測，只保留序號 1、5 的既有流程。序號 2、4、6、8 維持 RetinaFace 的 640×480 輸入，將臉框轉換到最終直向顯示座標後，再以正向人臉執行 FACE_LANDMARK，避免側向臉造成眼嘴點位偏移。序號 3、7 使用 RetinaFace 五點的眼睛與嘴巴上下關係判斷相機是否顛倒，僅將相機畫面、臉框及點位額外旋轉 180°，UI 始終維持正向。完整判定表記錄於 `diagnostics/driver-dms-8-orientation-test-matrix.md`。

閃退或整機重啟後，重新連線板端並執行：

```sh
tail -n 200 /data/app/driver-dms/logs/driver-dms.log
tail -n 200 /data/app/driver-dms/logs/driver-dms.log.1
sudo journalctl -b -1 -k --no-pager | tail -n 200
```

## 2026-10-09 實機讀回

- USB 偵錯串口重新連線成功：Windows `COM8`，`SERIAL-A CH342`，`115200`。
- 板上 APP 版本為 `0.1.1`，`landmark.py` 已改為與人臉偵測共用 nncase 2.11。
- GUI 啟動器的 `python3 main.py` 已持續運行超過 95 秒，讀回時 CPU 約 62.7%、記憶體約 5.1%，沒有退出。
- 程序的 stdin 是 `/dev/null`，stdout/stderr 是啟動器 socket；`journalctl` 和 APP 目錄均沒有既存 DMS log。
- 已驗證相機影格為 `640×480`，`face_landmark.kmodel` 可完成 KPU 推論並輸出 `(106, 2)`。
- 尚需由實際畫面確認 Eye／Mouth 數值、閉眼／打哈欠時間門檻與蜂鳴器。

0.1.2 已同步至板上並完成 20 秒相機、顯示與 KPU 整合運行，沒有 traceback。板上繪圖測試確認 `AWAKE`、`WARNING`、`DANGER` 分別產生綠、黃、紅點位像素。請從 GUI 重新點選 APP，以實際人臉確認點位位置及狀態切換效果。

0.1.3 已在板上實際播放黃色與紅色兩段合成旋律，測試程式退出碼為 0，板端確認兩個 WAV 均為 48 kHz、16-bit、雙聲道。新版主程式另完成 20 秒相機、顯示、KPU 與音訊初始化整合運行，沒有 traceback；測試以 `timeout` 結束後，請從 GUI 重新點選 APP。

0.1.4 已以 GUI 相同的 root 身分成功產生及播放兩種旋律，並由官方 `app-launcher` 點選啟動後持續運行超過 46 秒；讀回時主程式仍在運行，CPU 約 71.1%、記憶體約 5.3%，沒有再次退出。

0.1.5 已在板端以 root 完成編譯及 20 秒相機、顯示、KPU、IMU、觸控與音訊初始化整合測試，沒有 traceback 或觸控權限錯誤。另以同一張 640×480 相機影格模擬四方向推論；方向 0／2 的影格為 640×480，方向 1／3 為 480×640，四種尺寸均完成 KPU 偵測呼叫而沒有例外。實際旋轉後的視覺方向、點位貼合與右上角按鈕點擊仍需在螢幕上確認。

0.1.6 已修正上翻姿態的辨識回歸：FACE_LANDMARK 與人臉偵測固定使用原始 640×480 相機影格，完成點位、狀態及文字繪製後才依螢幕方向旋轉顯示。方向 2 恢復上一版使用的相機水平鏡像。板端已在方向 0、2 切換期間完成編譯及 20 秒 root 整合運行，沒有 traceback。右上角音量按鈕也已左右加寬並擴大觸控命中區。

0.1.7 已在板端驗證計時器的 180 秒等待、5 秒倒數、人臉出現重設及倒數結束事件；相機實際完成開啟、讀取、釋放、重新開啟與再次讀取。正式設定啟動後，FACE_LANDMARK、人臉框、眼嘴點位、相機按鈕及音量按鈕均顯示正常，沒有 traceback。

0.1.8 已在螢幕前翻方向 `2` 實機啟動並保存畫面；FACE_LANDMARK、人臉框、眼嘴點位、相機及音量按鈕均正常。啟動後的 kernel journal 只有 00:19:03 首次開啟相機所需的一組 ISP／MIPI open、reset 與 CMA 配置，持續運行及截圖期間沒有再次 release/open，也沒有 traceback。持久紀錄已成功寫入 `logs/driver-dms.log`。

0.1.9 已在板端連續啟動多次驗證。第二次啟動記錄 `Driver DMS handoff old_pid=...`，舊行程以狀態 143 收到 SIGTERM、執行清理並釋放硬體；新行程隨後成功開啟 `/dev/video7`。驗證期間始終只有一個 `main.py`，沒有 `Device or resource busy` traceback。

模型檔 SHA256：

```text
face_landmark.kmodel      01303BD27C50FF4D7A799B1A3ADC48B12A1A0E4515FF583CB667FDB66CE25C4A
face_detection_320.kmodel 56D35DED2A717FAFCC1A357FD6E634531FA1693E59C77707140D8C6E1693EAE9
prior_data_320.bin        B617D85D9B71110F775008E3BF2ECDA74B7B850BBF36334E6AE0C22A802F5C42
```
