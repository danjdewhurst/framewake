# Contributing to Framewake

Use [Discussions](https://github.com/danjdewhurst/framewake/discussions) for questions and early ideas.
Search [issues](https://github.com/danjdewhurst/framewake/issues) before filing a bug or feature request.
For sensitive reports use the [security policy](SECURITY.md).

## Reproduce the change

Use a replay, input sequence or tiny scene that shows the first incorrect tick. Include the display rate and worker count if they affect the result.

Fork the repository and create a branch from `main`. Follow the [README](README.md) to set up Blood 0.0.25 on Linux. Run these commands at the repository root.

```sh
blood check
blood lint
blood test --engine native
```

Tag any test that opens the SDL2 library with `@tag("sdl2")`. CI runs
the other native tests while it installs SDL2, then runs the tagged
tests. The local command above runs both groups.

CI also tests the experiments against your root packages and runs the
Node suites for the browser modules. After changing a 3D package or a
browser module, [run those checks](release/README.md#run-the-standard-ci-checks) too.

Start with a test that fails before the fix. For a visible change, show the result on the affected screen sizes with sample data. Include before and after images for existing views. For performance changes, compare the same workload on the same machine and build profile.

## Open a pull request

Keep the diff focused and use a Conventional Commit title such as `fix: preserve the original input`. Explain the outcome, tests and known gaps. Follow the [project conventions](AGENTS.md) and [code of conduct](CODE_OF_CONDUCT.md). We squash changes into `main`.

Prefer Blood and its official packages. Explain any new non-Blood runtime dependency, the alternatives considered, affected targets and boundary tests.

## Credit third-party work

Contribute only material you have permission to share. For each external asset, including fonts, models, textures and audio, record its path, creator, source URL, version, licence and modifications next to the asset. Include the required attribution and licence text in each distribution that contains it. Link the record in your PR. See the [Inter licence](site/public/inter-license.txt) for an existing notice. The repository [MIT licence](LICENSE) does not replace third-party terms.
