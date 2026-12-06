# Table example (scalar-v2)

The `judgments` fact is an array. The template repeats one body line per item with `{% for %}`:

```sh
docstate check --config docstate.toml --strict
docstate render --config docstate.toml
```

This requires `dialect = "scalar-v2"`.
