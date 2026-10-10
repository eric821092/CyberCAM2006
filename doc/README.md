# CanMV K230 離線繁體中文文件

此目錄是 [01Studio CanMV K230 官方文件](https://wiki.01studio.cc/docs/canmv_k230) 的離線整理版。

- 範圍：官方 sitemap 中 `/docs/canmv_k230` 節點以下的全部頁面。
- 文字：原簡體中文內容已轉換為臺灣正體中文；程式碼範例維持原樣。
- 圖片：文章內引用的圖片已下載至 `assets/`，每一頁均改為本機相對路徑。
- 連結：K230 範圍內的文件連結可離線瀏覽；外部連結維持指向原站或原服務。
- 來源：每個 HTML 文件頁首都保留官方原始網址。

## 使用方式

以瀏覽器直接開啟 `index.html`；或在本目錄啟動靜態檔案伺服器：

```powershell
Set-Location .\doc
python -m http.server 8000
```

然後瀏覽 `http://localhost:8000/`。

## 完整性與追溯

- `manifest.json`：每個本機頁面與其官方來源 URL 的對照、統計資料。
- `errors.tsv`：下載與解析問題清單；空檔案代表此次同步沒有錯誤。
- `../sync_k230_docs.py`：可重跑的同步工具。其使用 OpenCC 的簡體中文至臺灣正體中文轉換，並在同步時保留來源歸屬。

文件內容及圖片的著作權仍屬原始權利人；此離線副本僅供本專案內部參考使用。
