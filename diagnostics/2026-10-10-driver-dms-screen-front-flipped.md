# CyberCAM DMS 螢幕前翻狀態

- 記錄時間：2026-10-10 00:12:32（Asia/Taipei）
- 裝置：CyberCAM K230
- APP：Driver DMS 0.1.7
- 實體狀態：螢幕前翻
- IMU 方向值：`2`
- 截圖尺寸：640×480 PNG
- DMS 狀態：`AWAKE`／正常監測中
- 相機：開啟，按鈕顯示綠框
- 警示音：開啟，喇叭圖示顯示綠色聲波
- FACE_LANDMARK：人臉框、雙眼及嘴巴點位均為綠色
- 畫面數值：Eye `0.284 / 0.178`、Mouth `0.011 / 0.300`、FPS `7.3`
- 擷取時 SoC 溫度：72.789 °C
- 圖片 SHA-256：`23A5468CD21558B619FB97C8FA2AD1D412DAE8162D9E4F040CCF493F6F8E95B0`

截圖：[2026-10-10-driver-dms-screen-front-flipped.png](2026-10-10-driver-dms-screen-front-flipped.png)

截圖由運行中的 DMS `display_frame` 觸發保存，包含送往 Display 前的相機影像、狀態文字、106 點標記及觸控按鈕。板端與本機 PNG 的 SHA-256 相同。保存後確認只有一個 `python3 main.py` DMS 行程持續運行。
