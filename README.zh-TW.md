# docstate

把 Markdown 裡的事實從 JSON 產生出來；只要有一份副本偏離，建置就失敗。

[![test](https://github.com/XinBuilds/docstate/actions/workflows/test.yml/badge.svg)](https://github.com/XinBuilds/docstate/actions/workflows/test.yml)
[![PyPI](https://img.shields.io/pypi/v/docstate.svg)](https://pypi.org/project/docstate/)

| 語言 | README |
|---|---|
| English | [README.md](https://github.com/XinBuilds/docstate/blob/main/README.md) |
| 简体中文 | [README.zh-CN.md](https://github.com/XinBuilds/docstate/blob/main/README.zh-CN.md) |
| 繁體中文 | 本頁 |
| 日本語 | [README.ja.md](https://github.com/XinBuilds/docstate/blob/main/README.ja.md) |
| 한국어 | [README.ko.md](https://github.com/XinBuilds/docstate/blob/main/README.ko.md) |

一個狀態頁寫 28 次執行，JSON 裡是 31。頁面看起來還是最新的，所以沒人發現。`docstate` 用 JSON 產生標記區塊，並在 CI 裡檢查。兩邊對不上時，`check --strict` 結束碼 1，印出檔案、行號、期望值和實際值。

- `render` 只改 `BEGIN GENERATED` 和 `END GENERATED` 之間的內容，其他位元組不動。
- `check` 比對產生區塊與 JSON，並執行 `docstate.toml` 裡啟用的規則。
- `doctor` 顯示每條規則涵蓋多少檔案；規則比對到 0 個檔案時提出警告。
- Python 3.11+ 標準庫，沒有執行期相依套件。

## 什麼時候用

腳本已經產出 JSON，而人還在改它周圍的 Markdown 時，用 `docstate`。典型情境是專案 README、狀態頁和設計說明重複同一組數字。

整頁都由產生器產出，或只需要檢查連結、檢查文風時，不用它。

## 安裝

```sh
pipx install docstate
```

既有環境可以用 `pip install docstate`。

## 60 秒範例

```sh
git clone https://github.com/XinBuilds/docstate.git
cd docstate
cp -r examples/basic /tmp/docstate-demo
cd /tmp/docstate-demo

docstate check --config docstate.toml --strict
# 結束碼 0：區塊與 facts/status.json 一致

# 把 facts/status.json 裡的 "runs" 從 28 改成 31
docstate check --config docstate.toml --strict
# 結束碼 1：印出 docs/status.md，期望 31，實際 28

docstate render --config docstate.toml
docstate check --config docstate.toml --strict
# 結束碼 0
```

範例有四個部分：

```
facts/status.json       你自己的腳本產出的值
templates/status.md     帶 {{ status.runs }} 佔位符的 Markdown
docs/status.md          含標記區塊的文件
docstate.toml           把區塊對應到事實檔案和範本
```

文件裡用一對註解包住產生區域：

```markdown
<!-- BEGIN GENERATED: status-summary -->
- Runs: 28
- Intervened: 3
<!-- END GENERATED: status-summary -->
```

`render` 只替換這兩行註解之間的內容。註解不會出現在轉譯後的 Markdown 裡。

## 設定

最小的 `docstate.toml`：

```toml
version = 1
dialect = "scalar-v1"

[[facts]]
id = "status"
path = "facts/status.json"

[[blocks]]
id = "status-summary"
file = "docs/status.md"
facts = "status"
template = "templates/status.md"
```

路徑相對於設定檔。事實檔案可以放在設定目錄之外，按唯讀處理。`file` 和 `template` 必須以 `.md` 結尾，`facts` 必須以 `.json` 結尾。符號連結會被拒絕。

`scalar-v2` 增加逐行迴圈，用來產生表格列：

```markdown
| Check | Status |
|---|---|
{% for item in checks %}
| {{ item.name }} | {{ item.status }} |
{% endfor %}
```

迴圈標籤必須獨占整行，迴圈來源必須是 JSON 陣列。`if`、巢狀迴圈、索引、運算式和函式呼叫都沒有實作。範本不執行程式碼。

## `check` 能查什麼

所有規則都只作用於 `docstate.toml` 比對到的路徑。規則比對到 0 個檔案屬於設定錯誤，`doctor` 會報出來。

| 規則 | 查什麼 |
|---|---|
| 產生區塊 | 區塊內容與範本加 JSON 的產生結果不一致 |
| 相對連結 | 行內連結或圖片指向不存在的檔案 |
| frontmatter | 缺欄位、`status` 不合法、owner 的 `project_stage` 不一致、BOM、正文改了但沒複核 status |
| freshness | 日期欄位早於變更日誌裡最新的帶日期標題 |
| 提交錨點 | `external HEAD=<sha>` 與設定的倉庫和路徑不一致 |
| 禁用詞句 | 狀態詞句出現在 allow 清單之外 |
| 必填文字 | 文件缺少指定的文字模式 |
| 鍵作用域 | frontmatter 鍵出現在不允許使用它的檔案裡 |
| 引用指標 | registry 檔案裡的路徑無法按 `repo`、`external` 或 `vault` 根解析 |
| 依類型 frontmatter | 文件不符合它所屬類型的 schema |
| 目錄頁 | 目錄頁與磁碟目錄不一致 |

`check --json` 回傳計數和每條 finding 的 severity、kind、path、line、field、message。`doctor --json` 回傳每條規則的涵蓋數。

## 接入 CI

```yaml
- run: pipx install docstate
- run: docstate check --config docstate.toml --strict
```

`--strict` 遇到 error 級 finding 時結束碼 1。warning 只印出，不讓建置失敗；遷移規則時可以分兩步：先設 `warn`，清完基線再切 `error`。

用 pre-commit：

```yaml
repos:
  - repo: https://github.com/XinBuilds/docstate
    rev: v0.3.1
    hooks:
      - id: docstate
```

hook 在倉庫根目錄執行 `docstate check --strict`。它忽略檔案清單，因為檢查範圍由 docstate 自己的設定決定。

## 邊界

- `check` 不存取網路。
- 連結檢查只涵蓋行內相對檔案連結。外部連結和錨點用 [lychee](https://lychee.cli.rs/)。
- 文風規則不在範圍內。措辭和風格用 [Vale](https://vale.sh/)。
- `docstate` 證明文件與 JSON 一致，不證明 JSON 與事實一致。產出 JSON 的腳本要單獨測。
- 產生區塊不寫時間戳記。需要時間時用提交時間。
- `render` 先驗證所有目標檔案，再原子替換。沒有並行鎖；不要對同一棵樹並行 `render`。
- CI 涵蓋 Ubuntu 和 Windows 的 Python 3.11–3.13。macOS 程式碼支援，但不在 CI 矩陣裡。真實 Windows 倉庫仍可能出現路徑和換行字元問題，歡迎回報。

## 文件

- [範例](https://github.com/XinBuilds/docstate/tree/main/examples)
- [變更日誌](https://github.com/XinBuilds/docstate/blob/main/CHANGELOG.md)
- [發佈流程](https://github.com/XinBuilds/docstate/blob/main/RELEASING.md)
- [Issues](https://github.com/XinBuilds/docstate/issues)

## 授權條款

MIT。見 [LICENSE](https://github.com/XinBuilds/docstate/blob/main/LICENSE)。
