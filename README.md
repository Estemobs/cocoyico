# Cocoyico

Cocoyico is a custom Discord bot that saves and manages notes (called "tags" in the bot).

## Main features

- Tags **specific to each server**, stored in SQLite (`tags.sqlite3`)
- Create, show, edit, rename and delete tags
- **Permissions**: a tag can only be edited, renamed or deleted by its
  author or by a moderator (*Manage Messages* permission)
- No tag can ping `@everyone`, a role or a member
- Paginated list, however many tags there are

## Quick start (Linux, macOS)

1. Create a bot in the [Discord developer portal](https://discord.com/developers/applications), enable the **Message Content** intent, and copy its token.
2. Download `cocoyico-X.Y.Z.zip` from the latest release and unzip it.
3. In the folder, run:

   ```bash
   ./start.sh
   ```

The script needs Python 3.11 or newer. It installs the dependencies, asks for the token the first time, then starts the bot. Run it again to restart the bot.

## Manual installation

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Configuration

The bot token is read from the `COCOYICO_TOKEN` environment variable, or
otherwise from `secrets.json` at the root of the project:

```json
{ "cocoyico_token": "Your_Token_Here" }
```

In the Discord developer portal, the only privileged intent needed is
**Message Content**.

**Migration**: on first start, an old `tags.json` is imported
automatically (then renamed to `tags.json.imported`). These legacy tags
stay visible on every server; a server can replace them with its
own version with `;tagedit` (moderators).

## Start

```bash
python cocoyico.py
```

## Commands

| Command | Effect |
|---|---|
| `;tag <title>` | Show the content of a tag |
| `;taglist` | List the server's tags |
| `;addtag <title>` | Create a tag (the bot then asks for the content) |
| `;tagedit <title>` | Edit a tag (author or moderator) |
| `;tagrename <old> <new>` | Rename a tag without ever overwriting another one |
| `;removetag <title>` | Delete a tag (author or moderator) |
| `;help` | Show the help |
| `;server_list` | List of servers (bot owner only) |

## Tests

```bash
pip install -r requirements-dev.txt
flake8 cocoyico.py tags_store.py tests/ && pytest -q
```

## Project status

The features described above are available. See [CHANGELOG.md](CHANGELOG.md) for the versions.
Renovate automates the dependency updates.

