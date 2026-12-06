# docstate

Markdown に書いた事実を JSON から生成し、写しがずれたらビルドを失敗させます。

[![test](https://github.com/XinBuilds/docstate/actions/workflows/test.yml/badge.svg)](https://github.com/XinBuilds/docstate/actions/workflows/test.yml)
[![PyPI](https://img.shields.io/pypi/v/docstate.svg)](https://pypi.org/project/docstate/)

| 言語 | README |
|---|---|
| English | [README.md](https://github.com/XinBuilds/docstate/blob/main/README.md) |
| 简体中文 | [README.zh-CN.md](https://github.com/XinBuilds/docstate/blob/main/README.zh-CN.md) |
| 繁體中文 | [README.zh-TW.md](https://github.com/XinBuilds/docstate/blob/main/README.zh-TW.md) |
| 日本語 | このページ |
| 한국어 | [README.ko.md](https://github.com/XinBuilds/docstate/blob/main/README.ko.md) |

ステータスページには「28 回」と書いてある。JSON は 31。ページは最新に見えるので、誰も気づかない。`docstate` は JSON からマーカーで囲んだブロックを生成し、CI で照合します。食い違えば `check --strict` は終了コード 1 で、ファイル、行、期待値、実際の値を出力します。

- `render` は `BEGIN GENERATED` と `END GENERATED` の間だけを書き換え、他のバイトは変えません。
- `check` は生成ブロックと JSON を照合し、`docstate.toml` で有効にしたルールを実行します。
- `doctor` は各ルールが何ファイルを対象にしたかを表示し、0 件なら警告します。
- Python 3.11+ の標準ライブラリのみ。実行時の依存はありません。

## 使う場面

スクリプトが JSON を出力し、その周りの Markdown は人が編集している。そんなときに `docstate` を使います。プロジェクト README、ステータスページ、設計メモが同じ数字を繰り返す場合が典型です。

ページ全体を生成する場合や、リンク検査・文章校正だけが必要な場合は使いません。

## インストール

```sh
pipx install docstate
```

既存環境では `pip install docstate` を使います。

## 60 秒で試す

```sh
git clone https://github.com/XinBuilds/docstate.git
cd docstate
cp -r examples/basic /tmp/docstate-demo
cd /tmp/docstate-demo

docstate check --config docstate.toml --strict
# 終了コード 0：ブロックは facts/status.json と一致

# facts/status.json の "runs" を 28 から 31 に変更
docstate check --config docstate.toml --strict
# 終了コード 1：docs/status.md を出力し、期待値 31、実際の値 28

docstate render --config docstate.toml
docstate check --config docstate.toml --strict
# 終了コード 0
```

例は四つの部分でできています。

```
facts/status.json       自分のスクリプトが出力する値
templates/status.md     {{ status.runs }} などのプレースホルダーを含む Markdown
docs/status.md          マーカー付きブロックを含む文書
docstate.toml           ブロックを facts ファイルとテンプレートに対応づける設定
```

文書では生成範囲をコメントで挟みます。

```markdown
<!-- BEGIN GENERATED: status-summary -->
- Runs: 28
- Intervened: 3
<!-- END GENERATED: status-summary -->
```

`render` はこのコメント行の間だけを置き換えます。コメントはレンダリング後の Markdown には出ません。

## 設定

最小の `docstate.toml`：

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

パスは設定ファイルからの相対パスです。事実ファイルは設定ディレクトリの外に置けます。読み取り専用として扱います。`file` と `template` は `.md`、`facts` は `.json` で終わる必要があります。シンボリックリンクは拒否されます。

`scalar-v2` は表の行を生成するための行単位ループを追加します。

```markdown
| Check | Status |
|---|---|
{% for item in checks %}
| {{ item.name }} | {{ item.status }} |
{% endfor %}
```

ループタグは行全体を占める必要があります。ループ元は JSON 配列でなければなりません。`if`、ネストしたループ、インデックス、式、関数呼び出しは実装していません。テンプレートはコードを実行しません。

## `check` が検出するもの

すべてのルールは `docstate.toml` のパスにだけ適用されます。0 ファイルにしか当たらないルールは設定ミスで、`doctor` が報告します。

| ルール | 検出する内容 |
|---|---|
| 生成ブロック | ブロックの内容がテンプレートと JSON の生成結果と違う |
| 相対リンク | インラインリンクや画像の参照先ファイルがない |
| frontmatter | 必須フィールドの欠落、`status` の不正、owner の `project_stage` 不一致、BOM、本文だけ変わって status 未確認 |
| freshness | 日付フィールドが変更履歴の最新の日付見出しより古い |
| コミットアンカー | `external HEAD=<sha>` が設定したリポジトリとパスに一致しない |
| 禁止フレーズ | ステータス表現が allow の外に出ている |
| 必須テキスト | 指定したテキストパターンが文書にない |
| キーのスコープ | frontmatter のキーが許可されていないファイルにある |
| 参照ポインタ | registry のパスが `repo`、`external`、`vault` のルートで解決できない |
| 型別 frontmatter | 文書がその型の schema に合わない |
| カタログ | 目次ページとディレクトリ構成が一致しない |

`check --json` は件数と、各 finding の severity、kind、path、line、field、message を返します。`doctor --json` はルールごとの対象件数を返します。

## CI に組み込む

```yaml
- run: pipx install docstate
- run: docstate check --config docstate.toml --strict
```

`--strict` は error レベルの finding があると終了コード 1 を返します。warning は表示だけでビルドを失敗させません。ルールを移行するときは、まず `warn` で走らせ、基準をきれいにしてから `error` に切り替えられます。

pre-commit を使う場合：

```yaml
repos:
  - repo: https://github.com/XinBuilds/docstate
    rev: v0.3.1
    hooks:
      - id: docstate
```

hook はリポジトリのルートで `docstate check --strict` を実行します。対象範囲は docstate の設定で決まるため、ファイル一覧は使いません。

## 制限

- `check` はネットワークにアクセスしません。
- リンク検査はインラインの相対ファイルリンクだけです。外部リンクとアンカーは [lychee](https://lychee.cli.rs/) を使ってください。
- 文章ルールは対象外です。語句とスタイルは [Vale](https://vale.sh/) を使ってください。
- `docstate` が証明するのは文書と JSON の一致だけです。JSON と現実の一致は証明しません。JSON を作るスクリプトを別にテストしてください。
- 生成ブロックにタイムスタンプは入りません。必要ならコミット時刻を使ってください。
- `render` は全対象を検証してから原子的に置き換えます。ロックファイルはありません。同じツリーに対して並行して `render` しないでください。
- CI は Ubuntu と Windows の Python 3.11–3.13 を対象にしています。macOS はコード上サポートしていますが、CI マトリクスには入っていません。実際の Windows リポジトリではパスや改行コードの問題が残る可能性があります。報告を歓迎します。

## ドキュメント

- [サンプル](https://github.com/XinBuilds/docstate/tree/main/examples)
- [変更履歴](https://github.com/XinBuilds/docstate/blob/main/CHANGELOG.md)
- [リリース手順](https://github.com/XinBuilds/docstate/blob/main/RELEASING.md)
- [Issues](https://github.com/XinBuilds/docstate/issues)

## ライセンス

MIT。[LICENSE](https://github.com/XinBuilds/docstate/blob/main/LICENSE) を参照してください。
