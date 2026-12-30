# Generating personas

The generator is the `synthpkg` command (package [`privpkg/`](../privpkg/)). Rules build the structure of each persona. An optional LLM can write narrative text (emails, notes), take part in LLM-assisted activity planning, or perform LLM-guided refinement of the finished graph (the paper's study code: [`experiments/make/run-study.sh`](../experiments/make/run-study.sh) and `experiments/make/paired_long/`). LLM output is cached so a run can be replayed offline. Options: `synthpkg list all`, `synthpkg generate --help`. Docker variants of every command: [DOCKER.md](DOCKER.md). To extend the generator: [EXTENDING.md](EXTENDING.md).

## Without an LLM

No key needed. `--strict-offline` uses only bundled data and never touches the network. Without `--seed`, a random seed is drawn and printed, so pass `--seed` to repeat a run.

```bash
# Fully offline example (same output on every machine)
synthpkg generate -n 1 -a retiree -l AT --seed 18 --no-llm --strict-offline -o out/demo
```

`-a` is the archetype (kind of person, e.g. `retiree`) and `-l` the locale (country: AT, DE, FR, GB, US).

## With an LLM narrative

Put your provider's API key in `.env` (`AZURE_API_KEY`, `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`); for Azure, edit `<your-resource>` in [`examples/llm-config.example.json`](../examples/llm-config.example.json). This calls a paid API.

```bash
cp -n .env.example .env   # -n keeps an existing .env
synthpkg generate -n 1 --llm-provider openai --llm-model gpt-5.4-mini-2026-03-17 -o out/llm-demo
```

`--portrait photo` additionally calls an image API, so its key must also be in `.env`.

## Output

Each persona folder holds the graphs as Turtle and N-Quads; the four named graphs are described in [`ontology/README.md`](../ontology/README.md). Replay an LLM run offline by copying its `.narrative_cache/` and passing `--strict-offline`.

## View your personas

```bash
python -m viewer out/demo     # then open http://127.0.0.1:8000
```
