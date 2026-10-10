# Driver DMS 0.1.18 正常／閉眼照片驗證

2026-10-10 使用板上實際 walnutpi RetinaFace、nncase 2.11 與 `face_landmark.kmodel`，對使用者提供的 `sample_jpg/正常.PNG`、`sample_jpg/閉眼.PNG` 執行推論。原圖均為 848×1264，先等比例補邊至 640×480，再合成四方向及兩種鏡像狀態，共 16 組樣本。

| 項目 | 結果 |
|---|---|
| 原始偵測流程可取得有效臉框及點位 | 8／16 |
| 0.1.18 可取得有效臉框及 106 點 | 16／16 |
| 正常照片 Eye 範圍 | 0.254–0.270 |
| 閉眼照片 Eye 範圍 | 0.021–0.060 |
| 使用正常照片校正後，閉眼低於門檻 | 8／8 |
| 模擬事件計時 | 8／8：0 秒 AWAKE、1.5 秒 WARNING、3 秒 DANGER |

門檻直接使用 `Calibration` 的正常 Eye 中位數乘以 `0.65`，沒有為測試照片調整模型或門檻。重複推論的是同一張靜態圖，不能用來宣稱真人連續影格穩定度；合成鏡像也不代表直接量測了鉸鏈狀態。使用者另外確認目前版本「這版都正確」。

- [完整 JSON](results.json)：原圖 SHA-256、各方向舊／新結果、106 點、比例及閉眼事件檢查。
- [執行輸出](run.log)。
- [可重現腳本](../../tests/board_sample_validation.py)。
- [正常／方向 0](normal_mirror0_dir0_new.png)、[閉眼／方向 0](closed_mirror0_dir0_new.png)。
- [正常／方向 1](normal_mirror0_dir1_new.png)、[閉眼／方向 1](closed_mirror0_dir1_new.png)。
- [正常／方向 2](normal_mirror0_dir2_new.png)、[閉眼／方向 2](closed_mirror0_dir2_new.png)。
- [正常／方向 3](normal_mirror0_dir3_new.png)、[閉眼／方向 3](closed_mirror0_dir3_new.png)。

`*_old.png` 為原始偵測流程，`*_new.png` 為 0.1.18 補救流程；`mirror1` 是合成水平鏡像對照。
