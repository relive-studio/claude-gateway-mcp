# Contributing

Thanks for helping. Bug reports, model cards and gateway additions are all
welcome; see [`AGENTS.md`](AGENTS.md) for the project's rules and the
"adding a gateway" checklist.

## Before you open a pull request

- Run the offline suite: `python -m unittest discover -s tests -t . -v`
  (no keys, no network).
- Never include a key, a real `gateways.json`, or a `settings.json` in a commit
  or an issue. `claude-gateway-mcp report` produces a scrubbed report for you to
  review before posting.

## Licensing of contributions

This project is dual-licensed: the public code is under the
[GNU AGPL-3.0](LICENSE), and the copyright holder also offers it under a
separate commercial license (see the README). For that to stay possible, every
contribution needs to be licensable both ways.

By submitting a pull request, you agree that:

1. the contribution is your own work, or you have the right to submit it;
2. it is licensed to the public under the AGPL-3.0; and
3. you grant illyacordoba (the copyright holder) a perpetual, worldwide,
   non-exclusive, royalty-free, irrevocable license to use, modify and
   relicense the contribution under other terms, including commercial ones.

You keep the copyright in your contribution. If you cannot agree to point 3,
say so in the pull request before it is merged.
