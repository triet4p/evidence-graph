# Evidence Graph

An independent consumer package built on [Codology](https://github.com/triet4p/codology)
declarations: typed object types, links, and governed read-only functions
over evidence records.

## Status

Scaffold only. The package layout, build configuration, and the
`evidence-graph` command entry point exist; the consumer runtime wiring
is not implemented yet.

## Requirements

- Python 3.13 or newer
- The Codology runtime, installed from its wheel file (Codology is not
  published to a package index):

```bash
uv pip install --no-index --no-deps codology-0.1.0-py3-none-any.whl
uv pip install --no-index .
```

## Usage

```bash
evidence-graph --version
```
