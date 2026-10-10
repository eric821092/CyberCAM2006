# CyberCAM Driver DMS

CyberCAM 官方 Debian 映像檔可點選啟動的獨立 DMS APP。使用 Kendryte `face_landmark.kmodel` 產生 106 個人臉點位，偵測持續閉眼與打哈欠，在螢幕顯示狀態並使用板載 I²S 音訊播放合成警示旋律。

## 上機

將 [安裝包](dist/driver-dms-cybercam-0.1.18.zip) 解壓，複製其中整個 `driver-dms` 資料夾到 CyberCAM 的 `/data/app/`。回到開機後的 APP 畫面，點選「駕駛監控 DMS」。如圖示未出現，重新啟動 CyberCAM。

完整安裝、校正、測試與模型來源見 [APP 說明](app/ai-vision/driver-dms/README.md)。0.1.18 補上側向／倒向人臉的自動偵測補救，保留既有前翻顯示與 UI 轉換；2026-10-10 使用者確認「這版都正確」，作為後續開發基準。

## 開發其他 APP 前先讀

[CyberCAM APP 開發參考](CYBERCAM-APP-DEVELOPMENT.md) 整理已驗證的影像／推論／UI 座標順序、可重用程式、螢幕翻轉與 IMU 的差別，以及 KPU 尺寸、旋轉符號、硬體鏡像重設、runtime 衝突與相機占用等曾經失敗的做法。

[正常／閉眼照片驗證](diagnostics/sample-photos-0.1.18/README.md)：兩張照片合成 16 組旋轉／鏡像樣本，全部取得有效 106 點，8 組閉眼對照全部通過。
