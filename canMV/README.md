# CanMV K230 離線繁體中文文件

本目錄為 [Kendryte CanMV K230 官方文件](https://www.kendryte.com/k230_canmv/zh/main/quick_start.html) 的離線整理版。

- 範圍：`/k230_canmv/zh/main/` 文件樹內、由官方入口頁可達的 HTML 文件。
- 文字：原簡體中文轉換為臺灣正體中文；程式碼區塊維持原樣。
- 圖片：文章圖片儲存在 `assets/`，頁面改為本機相對連結。
- 瀏覽：開啟 `index.html` 後，左側目錄固定寬度 15%，點選項目會在右側顯示內容。
- 追溯：每個文件頁首保留官方來源網址；`manifest.json` 提供來源與檔案對照，空白的 `errors.tsv` 表示同步無錯誤。

可直接開啟 `index.html`，或於本目錄執行：

```powershell
python -m http.server 8000
```

再瀏覽 `http://localhost:8000/`。

內容與圖片著作權仍屬原始權利人；此副本僅供本專案內部離線參考。
