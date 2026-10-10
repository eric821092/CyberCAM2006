# CyberCAM DMS COM8 終端紀錄摘錄

來源：2026-10-09 在 Windows 偵測到的 `SERIAL-A CH342 (COM8)`；登入 CyberCAM 後於板上執行：

```sh
cd /data/app/driver-dms && python3 -u main.py
```

當時完整程式啟動時，終端 traceback 的關鍵部分：

```text
File "/data/app/driver-dms/main.py", line 93, in main
    landmark = FaceLandmark106(HERE / "face_landmark.kmodel")
File "/data/app/driver-dms/landmark.py", line 12, in __init__
    nn = get_nncase("2.10")
ImportError: Failed to import .nncase_2_10 from walnutpi_kpu:
    generic_type: type "TensorDesc" is already registered!
```

這是先前即時終端輸出的**摘錄**，不是板上預先存在的日誌檔。板上原本的 `run.sh` 沒有將 stdout/stderr 寫入檔案。

修正後的板上讀回與驗證：

```text
get_nncase("2.11")
LANDMARK_ON_211_OK
DETECT_ON_210_OK
LANDMARK_INFERENCE_OK (106, 2) 152.48870849609375 377.9273986816406
FRAME True (480, 640, 3)
DETECTION 0
```

之後以 `timeout 15 sh run.sh` 運行 15 秒，終端輸出顯示顯示器與 `/dev/video7` 初始化，沒有 traceback。當時未從 GUI 圖示點擊驗證；人臉偵測結果 0 代表採樣影格沒有偵測到臉，不能證明眼睛或嘴巴功能通過。
