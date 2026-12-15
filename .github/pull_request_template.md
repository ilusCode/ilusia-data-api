## What changes

<!-- What the change does and why, in a few lines. -->

## Checks

- [ ] `ruff check .` and `ruff format --check .` pass.
- [ ] `python -m pytest` passes.
- [ ] The image builds and the container is healthy.
- [ ] Ilusia still reads and saves its data through the API, and `tests/test_node_parity.py` passes: the writes are the Node service's, byte for byte.
- [ ] CHANGELOG (Unreleased) and README are updated.
- [ ] No keys, passwords, connection strings, server names, backups or customer data are included.
