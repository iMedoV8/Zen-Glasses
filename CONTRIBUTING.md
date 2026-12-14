# Contributing to Zen Glasses

Thank you for helping. This began as a course project by three students, so small, clear changes are the easiest to review.

## Before you start

- **A bug or a question:** open an issue. Say what you did, what you expected and what happened. Please leave out pictures of people, recordings and keys.
- **A small fix:** open a pull request straight away.
- **A new feature:** open an issue first, so we can agree on it before you spend time on it.

## Make a change

1. Fork the repository, then run `make setup`.
2. Create a branch.
3. Write a test that fails, then the code that makes it pass.
4. Run the same checks we do:

   ```bash
   make check      # style and tests
   make smoke      # the whole training pipeline on fake data
   make security   # looks for secrets; needs gitleaks
   ```

5. Open a pull request. Say what changed, how you tested it and what you could not test. Add a screenshot if a page changed.

You don't need the datasets, a GPU or any cloud key for these checks.

## Three rules we never bend

- **Nothing personal goes into git:** no faces, voices, recordings, datasets, model weights or keys. A test checks for the common file types.
- **Experiments stay honest:** choose settings on validation data only, and report the results that did not work too.
- **Strangers stay unknown:** the app learns a face only when the wearer names the person.

The full rules are in [RULES.md](RULES.md). If you use a coding assistant, point it to [AGENTS.md](AGENTS.md), and check its work before you send it.

Your contribution will be under the project's [MIT licence](LICENSE).
