# Repository Guidelines

## Project Structure & Module Organization

This repository currently contains no application code, tests, assets, or build configuration. Establish the project layout when adding the initial implementation, and update this guide to reflect the actual directories.

Keep application code, automated tests, and static assets in distinct locations. For example, `src/`, `tests/`, and `assets/` are reasonable starting points if they suit the chosen stack. Group related functionality into focused modules.

## Build, Test, and Development Commands

No development, build, lint, or test commands are configured yet. When introducing tooling, document the exact installation and execution commands in `README.md` and summarize them here. Ensure documented commands work from the repository root, and identify any required runtime versions or environment variables.

## Coding Style & Naming Conventions

Follow the conventions of the language and framework selected for the project. Configure a formatter and linter early, and commit their configuration so contributors use consistent rules. Use the formatter's indentation defaults rather than introducing competing styles.

Choose descriptive names, keep naming consistent within each module, and avoid unrelated formatting changes in functional patches.

## Testing Guidelines

No testing framework or coverage threshold is currently defined. Add automated tests alongside new behavior once a framework is selected. Cover expected behavior, boundary cases, and failure paths. Name tests after the behavior they verify, and document the test discovery pattern and execution command.

## Commit & Pull Request Guidelines

No Git history is available to establish existing commit conventions. Use concise, imperative commit subjects, such as `Add initial project configuration`, and keep each commit focused.

Pull requests should explain the purpose, summarize changes, describe validation performed, and link relevant issues. Include screenshots for visible interface changes. Explicitly state when tests could not be run and why.

## Security & Configuration

Never commit credentials or local secrets. Provide example configuration with placeholder values, and exclude local environment files and generated artifacts through `.gitignore` when introducing them.
