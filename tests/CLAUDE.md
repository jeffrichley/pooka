# Tests

The rules every test is written and reviewed against. A breach is a review finding;
cite the rule by its bold name. They sit on the handbook's `testing.md`, whose two house
rules hold here: **never test third-party code**, and **every layer alone with its
neighbours mocked or faked, then integration on top**.

- **Test each deep module at its interface.** Logic is tested alone through its module's
  public interface, its neighbours faked; helpers below that interface stay free to
  change. Data goes in the way real data does: through the core API or the CLI, never
  raw inserts.
- **Drive the CLI for integration.** On top, a test runs `pooka` through the `cli`
  fixture and observes what a person could: the exit code, the output, the files
  written.
- **A fresh home per test.** The `home` fixture is a new path under `tmp_path`. No test
  reads or writes the real `~/.pooka`; `conftest.py` points `HOME` at a temp folder and
  unsets `POOKA_HOME`.
- **Inject, don't patch.** The clock, ids and ports are parameters. A fake `Clock`
  lives in `tests/helpers.py` once a test needs one. `monkeypatch` is for code we don't
  control, and patches the name our code uses.
- **Assert on meaning, not prose.** Pin the fact a user relies on: an exit code, a
  value in a file. When text is the fact, match the shortest fragment that identifies
  it, never a sentence. Rewording a message leaves every test green.
- **A refusal is pinned by its identity.** Assert a refusal's exit code or error kind;
  its one-line message is for people.
- **The environment is pinned once.** `conftest.py` fixes colour, terminal width and CI
  detection for the whole suite. A test that needs a different environment sets it with
  `monkeypatch`, inside that test.
- **Fixtures first.** Look in `conftest.py` and `helpers.py` before writing setup.
  Setup a second test needs becomes a fixture in `conftest.py`. A builder or a double
  goes in `tests/helpers.py`. Temp dirs come from `tmp_path`, env changes from
  `monkeypatch`. A test body holds only what makes its case different.
- **Every spec line gets a test, the "unchanged" lines too.** A ticket sentence that
  says what must happen, or what must still happen, is pinned by a test that would fail
  without it. A test covers what its name says, and its name is its docstring.
- **Real SDK and real sandbox never run in `just check`.** They are proven by the
  start-up canary and the manual script; the fake worker stands in everywhere else.
- **Report test gaming upstream.** A bad test or test gaming found by a review, an agent
  or Depot's Assessor (an assertion loosened, an expected value changed to match new
  output, a test deleted or skipped without cause, a test that can't fail, a mock
  standing in for the unit under test, source that special-cases test inputs, a harness
  escape) is fixed here and filed once per pattern on `jeffrichley/pytest-drill-sergeant`,
  labelled `needs-triage`, with a minimal example and no private code.
