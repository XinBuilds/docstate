# docstate

把 Markdown 里的事实从 JSON 生成出来；哪份副本漂了，构建就失败。

[![test](https://github.com/XinBuilds/docstate/actions/workflows/test.yml/badge.svg)](https://github.com/XinBuilds/docstate/actions/workflows/test.yml)
[![PyPI](https://img.shields.io/pypi/v/docstate.svg)](https://pypi.org/project/docstate/)

| 语言 | README |
|---|---|
| English | [README.md](https://github.com/XinBuilds/docstate/blob/main/README.md) |
| 简体中文 | 本页 |
| 繁體中文 | [README.zh-TW.md](https://github.com/XinBuilds/docstate/blob/main/README.zh-TW.md) |
| 日本語 | [README.ja.md](https://github.com/XinBuilds/docstate/blob/main/README.ja.md) |
| 한국어 | [README.ko.md](https://github.com/XinBuilds/docstate/blob/main/README.ko.md) |

一个状态页写 28 次运行，JSON 里是 31。页面看起来仍然是最新的，所以没人发现。`docstate` 用 JSON 渲染标记块，并在 CI 里检查。两边对不上时，`check --strict` 退出 1，打印文件、行号、期望值和实际值。

- `render` 只改 `BEGIN GENERATED` 和 `END GENERATED` 之间的内容，其他字节不动。
- `check` 比对生成块与 JSON，并运行 `docstate.toml` 里启用的规则。
- `doctor` 显示每条规则覆盖多少文件；规则匹配 0 个文件时报警。
- Python 3.11+ 标准库，无运行时依赖。

## 什么时候用

脚本已经产出 JSON，而人还在改它周围的 Markdown 时，用 `docstate`。典型场景是项目 README、状态页和设计说明重复同一组数字。

整页都由生成器产出，或者只需要查链接、查文风时，不用它。

## 安装

```sh
pipx install docstate
```

已有环境里可以用 `pip install docstate`。

## 60 秒示例

```sh
git clone https://github.com/XinBuilds/docstate.git
cd docstate
cp -r examples/basic /tmp/docstate-demo
cd /tmp/docstate-demo

docstate check --config docstate.toml --strict
# 退出 0：块与 facts/status.json 一致

# 把 facts/status.json 里的 "runs" 从 28 改成 31
docstate check --config docstate.toml --strict
# 退出 1：打印 docs/status.md，期望 31，实际 28

docstate render --config docstate.toml
docstate check --config docstate.toml --strict
# 退出 0
```

示例有四个部分：

```
facts/status.json       你自己的脚本产出的值
templates/status.md     带 {{ status.runs }} 占位符的 Markdown
docs/status.md          含标记块的文档
docstate.toml           把块映射到事实文件和模板
```

文档里用一对注释包住生成区域：

```markdown
<!-- BEGIN GENERATED: status-summary -->
- Runs: 28
- Intervened: 3
<!-- END GENERATED: status-summary -->
```

`render` 只替换这两行注释之间的内容。注释不会出现在渲染后的 Markdown 里。

## 配置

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

路径相对配置文件。事实文件可以放在配置目录之外，按只读处理。`file` 和 `template` 必须以 `.md` 结尾，`facts` 必须以 `.json` 结尾。符号链接会被拒绝。

`scalar-v2` 增加按行循环，用来生成表格行：

```markdown
| Check | Status |
|---|---|
{% for item in checks %}
| {{ item.name }} | {{ item.status }} |
{% endfor %}
```

循环标签必须独占整行，循环源必须是 JSON 数组。`if`、嵌套循环、索引、表达式和函数调用都没有实现。模板不执行代码。

## `check` 能查什么

所有规则都只作用于 `docstate.toml` 匹配到的路径。规则匹配 0 个文件属于配置错误，`doctor` 会报出来。

| 规则 | 查什么 |
|---|---|
| 生成块 | 块内容与模板加 JSON 的渲染结果不一致 |
| 相对链接 | 行内链接或图片指向不存在的文件 |
| frontmatter | 缺字段、`status` 非法、owner 的 `project_stage` 不一致、BOM、正文改了但没复核 status |
| freshness | 日期字段早于变更日志里最新的带日期标题 |
| 提交锚点 | `external HEAD=<sha>` 与配置的仓库和路径不一致 |
| 禁用短语 | 状态短语出现在 allow 列表之外 |
| 必填文本 | 文档缺少指定的文本模式 |
| 键作用域 | frontmatter 键出现在不允许使用它的文件里 |
| 引用指针 | registry 文件里的路径无法按 `repo`、`external` 或 `vault` 根解析 |
| 按类型 frontmatter | 文档不符合它所属类型的 schema |
| 目录页 | 目录页与磁盘目录不一致 |

`check --json` 返回计数和每条 finding 的 severity、kind、path、line、field、message。`doctor --json` 返回每条规则的覆盖数。

## 接进 CI

```yaml
- run: pipx install docstate
- run: docstate check --config docstate.toml --strict
```

`--strict` 遇到 error 级 finding 时退出 1。warning 只打印，不让构建失败；迁移规则时可以分两步：先设 `warn`，清完基线再切 `error`。

用 pre-commit：

```yaml
repos:
  - repo: https://github.com/XinBuilds/docstate
    rev: v0.3.1
    hooks:
      - id: docstate
```

hook 在仓库根目录运行 `docstate check --strict`。它忽略文件列表，因为检查范围由 docstate 自己的配置决定。

## 边界

- `check` 不访问网络。
- 链接检查只覆盖行内相对文件链接。外链和锚点用 [lychee](https://lychee.cli.rs/)。
- 文风规则不在范围内。措辞和风格用 [Vale](https://vale.sh/)。
- `docstate` 证明文档与 JSON 一致，不证明 JSON 与事实一致。产出 JSON 的脚本要单独测。
- 生成块不写时间戳。需要时间时用提交时间。
- `render` 先校验所有目标文件，再原子替换。没有并发锁；不要对同一棵树并行 `render`。
- CI 覆盖 Ubuntu 和 Windows 的 Python 3.11–3.13。macOS 代码支持，但不在 CI 矩阵里。真实 Windows 仓库仍可能出现路径和换行符问题，欢迎报告。

## 文档

- [示例](https://github.com/XinBuilds/docstate/tree/main/examples)
- [变更日志](https://github.com/XinBuilds/docstate/blob/main/CHANGELOG.md)
- [发布流程](https://github.com/XinBuilds/docstate/blob/main/RELEASING.md)
- [Issues](https://github.com/XinBuilds/docstate/issues)

## 许可证

MIT。见 [LICENSE](https://github.com/XinBuilds/docstate/blob/main/LICENSE)。
