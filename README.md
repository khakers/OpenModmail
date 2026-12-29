<div align="center">
  <br>
  <strong><i>Fork² of a feature-rich Modmail bot for Discord written in Python.</i></strong>
  <br>
  <br>
<img src='https://github.com/raidensakura/modmail/assets/38610216/106e8fa3-6f8e-4b00-9968-f5c2f3108da0' align='center' width=500>
</div>

> [!NOTE]
> This is a  *hard* fork of modmail by khakers based on [raidensakura](https://github.com/raidensakura)'s fork
> of modmail.
> This fork is not affiliated with the original modmail project.
>
> It was done to add features that were not being added to the original modmail project due slow PR merges and to
> better align with what I wanted for modmail-viewer (and now modmail-view-ts).
> You probably shouldn't use this, but if you for some reason do, it does have some extra features, fixes, and bugs.
> I try to fix issues that I've caused as quickly as is reasonable, but my time is very limited.

I am the developer of [modmail-viewer](https://github.com/khakers/modmail-viewer) and [modmail-viewer-ts](https://github.com/khakers/modmail-viewer-ts), which are the recommended way to view
logs for this fork.

## Features

* **Highly Customisable:**
  * Bot activity, prefix, category, log channel, etc.
  * Command permission system.
  * Interface elements (color, responses, reactions, etc.).
  * Snippets and *command aliases*.
  * Minimum duration for accounts to be created before allowed to contact Modmail (`account_age`).
  * Minimum length for members to be in the guild before allowed to contact Modmail (`guild_age`). 

* **Advanced Logging Functionality:**
  * When you close a thread, Modmail will generate a log link and post it to your log channel.
  * Native Discord dark-mode feel.
  * Markdown/formatting support.
  * Login via Discord to protect your logs (optional feature).
  * See past logs of a user with `?logs`.
  * Searchable by text queries using `?logs search`.
  * **S3 Attachment Archival:** Archive message attachments to durable S3 storage to preserve access beyond Discord's URL expiration (~7 days). Supports AWS S3 and S3-compatible services.

* **Robust implementation:**
  * Schedule tasks in human time, e.g. `?close in 2 hours silently`.
  * Editing and deleting messages are synced.
  * Support for a diverse range of message contents (multiple images, files).
  * Paginated commands interfaces via reactions.


## Installation

### Running the Docker Image

This guide assume you already have Docker or Docker Compose installed.

- Running with docker:
  ```console
  $ docker run --env-file=.env --name=modmail ghcr.io/khakers/openmodmail:latest
  ```
- Running with Docker Compose:
    ```console
    $ docker compose up -d
    ```
> [!NOTE]
> You should always view the docker compose file to understand the services that it runs and modify it to your wishes.
>
> I always recommend using a specific tagged release or commit as your image ( i.e. ghcr.io/khakers/openmodmail:sha-32asfd7 or an immutable sha256 hash)
    
  
### Docker image tags

To pin to a specific version, use an immutable version tag (e.g. `ghcr.io/khakers/openmodmail:5.0.0`), a commit tag (e.g. `ghcr.io/khakers/openmodmail:sha-24286a`), or an image digest (`@sha256:...`).

Available release channels:
- `latest`: Latest stable SemVer release (recommended for production).
- `5`, `5.0`, `5.0.0`: Major, minor, and exact stable SemVer release tags.
- `next`: Latest prerelease tag (e.g. `alpha`, `beta`, `rc`).
- `edge` / `stable`: Builds from the default trunk branch (unreleased changes).
- `sha-<commit>`: Exact commit build.

### Image tag variants

All channels and version tags are published in four variants:
- *(no suffix)*: Default image.
- `-supportutils`: Includes a fixed version of the `supportutils` package used by several plugins.
- `-pip`: Includes `pip` installed into the virtual environment (required by some plugins).
- `-supportutils-pip`: Includes both `supportutils` and `pip`.
    
## Plugins

Modmail supports the use of third-party plugins to extend or add functionalities to the bot.
Plugins allow niche features as well as anything else outside the scope of core Modmail functionality. 

## Support & Issues

Issues with the bot can be opened through [GitHub Issues](https://github.com/khakers/OpenModmail/issues/new/choose).

## Releasing

OpenModmail uses SemVer tags (`vX.Y.Z`, `vX.Y.Z-alpha.N`, etc.) with `pyproject.toml` as the single source of truth for the bot version.

- **Via GitHub Actions (recommended):** Run the **Prepare Release** workflow (`workflow_dispatch`) to bump `pyproject.toml` and promote `# [UNRELEASED]` in `CHANGELOG.md`. In default `pr` mode, it opens a release PR; merging it creates a **Draft GitHub Release**, and publishing that draft creates the tag and publishes the GHCR images across all variants. (Direct mode is also available when a `RELEASE_TOKEN` secret is configured.)
- **Locally via CLI:** Run `pdm run release cut <patch|minor|major|alpha|beta|rc|finalize|X.Y.Z>` (or `python scripts/release.py cut ...`), then push with `git push --follow-tags`. Tag pushes verify the version matches `pyproject.toml`, create the GitHub Release, and publish the Docker images.

## Contributing

Check out the [contributing guidelines](https://github.com/khakers/OpenModmail/blob/stable/.github/CONTRIBUTING.md) before you get started.

The `develop` branch is deprecated. `stable` is the sole trunk branch (planned to be renamed to `main`); create feature branches from it and open pull requests back to trunk.

This project has included pre-commit script that automatically runs black and ruff linter on every commit.

1. Install development dependencies inside pdm
    ```console
    $ pdm sync -d
    ```
2. Install the pre-commit hook
    ```console
    $ pdm install --plugins
    ```
   The pre-commit hook should be automatically installed
    
Alternatively, you can also lint the codebase manually

```console
$ black .
$ ruff .
```
