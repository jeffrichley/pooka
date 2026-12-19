# Pooka

Leave the work out. It's done by morning.

Pooka is a small team of AI agents you own. It does the recurring work while you're away and only comes to you when there's a decision to make.

**Status:** early development. Only `pooka init` works so far. Watch or star the repo to follow along.

```sh
uv tool install git+https://github.com/jeffrichley/pooka
pooka init          # creates ~/.pooka (or $POOKA_HOME, or --home <dir>)
```

An example Team to try is in `examples/hello-team.yaml`: a Lead and a Scribe that adds a line to `notes.md` every 5 minutes.

```sh
pooka team import examples/hello-team.yaml
```

- Website: https://pooka.sh (coming later)
- PyPI: `pooka` · npm: `pooka-ai` (placeholders for now)

The name comes from the púca of Irish folklore: a shapeshifting spirit that, in some tellings, helps on the farm through the night.

## License

MIT
