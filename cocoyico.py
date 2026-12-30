"""Cocoyico: a Discord bot for per-server notes ("tags")."""
import asyncio
import json
import os
import sys

import discord
from discord.ext import commands

from tags_store import TagError, TagStore, paginate

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.environ.get("COCOYICO_DB", os.path.join(BASE_DIR, "tags.sqlite3"))
LEGACY_JSON = os.path.join(BASE_DIR, "tags.json")
SECRETS_PATH = os.path.join(BASE_DIR, "secrets.json")
THUMBNAIL = "https://i.imgur.com/zV874EI.png"
ANSWER_TIMEOUT = 120

# Only the "message content" intent is needed (prefixed commands and
# typing a tag's content): no unnecessary privileged intents.
intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(
    command_prefix=";",
    intents=intents,
    help_command=None,
    # A tag must never be able to ping @everyone, a role or a member.
    allowed_mentions=discord.AllowedMentions.none(),
)
store = TagStore(DB_PATH)


def is_moderator(member) -> bool:
    perms = getattr(member, "guild_permissions", None)
    return bool(perms and (perms.manage_messages or perms.administrator))


async def ask(ctx, prompt: str):
    """Ask the command's author for an answer; None on timeout or cancel."""
    await ctx.send(f"{prompt} *(type `cancel` to stop, {ANSWER_TIMEOUT} s)*")

    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel

    try:
        answer = await bot.wait_for("message", check=check, timeout=ANSWER_TIMEOUT)
    except asyncio.TimeoutError:
        await ctx.send("⏱️ Timed out, nothing was changed.")
        return None
    if answer.content.strip().lower() in ("cancel", "annuler"):
        await ctx.send("Cancelled.")
        return None
    if answer.content.startswith(bot.command_prefix):
        # The answer is also run as a command; storing it as content is never intended.
        await ctx.send("❌ The answer looks like a command, nothing was changed.")
        return None
    return answer.content


async def ensure_can_modify(ctx, title: str) -> bool:
    if store.get(ctx.guild.id, title) is None:
        await ctx.send(f"❌ No tag “{title}”.")
        return False
    if not store.can_modify(ctx.guild.id, title, ctx.author.id, is_moderator(ctx.author)):
        await ctx.send("❌ Only the tag's author or a moderator (*Manage Messages* permission) can change it.")
        return False
    return True


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}, {len(bot.guilds)} server(s)")
    await bot.change_presence(activity=discord.Game(name=";help"))


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"❌ Missing argument: `{error.param.name}`. See `;help`.")
    elif isinstance(error, commands.NoPrivateMessage):
        await ctx.send("❌ This command only works on a server.")
    elif isinstance(error, commands.UserInputError):
        await ctx.send("❌ Invalid arguments (unclosed quote?). See `;help`.")
    elif isinstance(error, commands.NotOwner):
        await ctx.send("❌ Only the bot's owner can use this command.")
    elif isinstance(error, commands.CommandNotFound):
        return
    else:
        print(f"Error in ;{ctx.command}: {error!r}", file=sys.stderr)
        await ctx.send("❌ An unexpected error occurred.")


@bot.command()
@commands.guild_only()
async def addtag(ctx, *, title: str):
    if store.get(ctx.guild.id, title) is not None:
        return await ctx.send(f"❌ The tag “{title}” already exists.")
    content = await ask(ctx, f"Content of the tag “{title}”:")
    if content is None:
        return
    try:
        store.add(ctx.guild.id, title, content, ctx.author.id)
    except TagError as exc:
        return await ctx.send(f"❌ {exc}")
    await ctx.send(f"✅ Tag “{title}” created.")


@bot.command()
@commands.guild_only()
async def removetag(ctx, *, title: str):
    if not await ensure_can_modify(ctx, title):
        return
    try:
        store.remove(ctx.guild.id, title)
    except TagError as exc:
        return await ctx.send(f"❌ {exc}")
    await ctx.send(f"🗑️ Tag “{title}” deleted.")


@bot.command()
@commands.guild_only()
async def tagedit(ctx, *, title: str):
    if not await ensure_can_modify(ctx, title):
        return
    content = await ask(ctx, f"New content of the tag “{title}”:")
    if content is None:
        return
    # The tag or the user's rights may have changed during the wait.
    if not await ensure_can_modify(ctx, title):
        return
    try:
        store.edit(ctx.guild.id, title, content, ctx.author.id)
    except TagError as exc:
        return await ctx.send(f"❌ {exc}")
    await ctx.send(f"✅ Tag “{title}” updated.")


@bot.command()
@commands.guild_only()
async def tagrename(ctx, old_title: str, *, new_title: str):
    if not await ensure_can_modify(ctx, old_title):
        return
    try:
        store.rename(ctx.guild.id, old_title, new_title, ctx.author.id)
    except TagError as exc:
        return await ctx.send(f"❌ {exc}")
    await ctx.send(f"✅ Tag “{old_title}” renamed to “{new_title}”.")


@bot.command()
@commands.guild_only()
async def tag(ctx, *, title: str):
    row = store.get(ctx.guild.id, title)
    if row is None:
        return await ctx.send(f"❌ No tag “{title}”. See `;taglist`.")
    if not row["content"].strip():
        return await ctx.send(f"❌ The tag “{title}” is empty.")
    await ctx.send(row["content"])


@bot.command()
@commands.guild_only()
async def taglist(ctx):
    titles = store.list_titles(ctx.guild.id)
    if not titles:
        return await ctx.send("No tags on this server. Create one with `;addtag <title>`.")
    pages = paginate([f"• {t}" for t in titles])
    for number, page in enumerate(pages, start=1):
        title = f"Tags ({len(titles)})" + (f", page {number}/{len(pages)}" if len(pages) > 1 else "")
        embed = discord.Embed(title=title, description=page, color=discord.Color.green())
        embed.set_thumbnail(url=THUMBNAIL)
        await ctx.send(embed=embed)


@bot.command()
@commands.is_owner()
async def server_list(ctx):
    """Bot owner only: the list of servers does not need to be public."""
    names = [f"• {g.name} ({g.member_count} members)" for g in bot.guilds]
    if not names:
        return await ctx.send("The bot is not on any server.")
    for page in paginate(names):
        await ctx.send(embed=discord.Embed(title="Servers", description=page, color=discord.Color.blue()))


@bot.command(name="help")
async def help_command(ctx):
    embed = discord.Embed(title="Commands", color=discord.Color.green())
    embed.set_thumbnail(url=THUMBNAIL)
    for name, value in [
        ("tag <title>", "Show the content of a tag."),
        ("taglist", "List the server's tags."),
        ("addtag <title>", "Create a tag (the bot then asks for the content)."),
        ("tagedit <title>", "Edit the content of a tag (author or moderator)."),
        ("tagrename <old> <new>", "Rename a tag (author or moderator)."),
        ("removetag <title>", "Delete a tag (author or moderator)."),
    ]:
        embed.add_field(name=f";{name}", value=value, inline=False)
    await ctx.send(embed=embed)


def load_token() -> str:
    token = os.environ.get("COCOYICO_TOKEN")
    if token:
        return token
    try:
        with open(SECRETS_PATH, encoding="utf-8") as handle:
            return json.load(handle)["cocoyico_token"]
    except (OSError, KeyError, json.JSONDecodeError) as exc:
        sys.exit(f"Token not found (COCOYICO_TOKEN variable or secrets.json): {exc}")


def main():
    try:
        imported = store.import_legacy_json(LEGACY_JSON)
    except TagError as exc:
        print(f"WARNING: {exc} The file is left in place.", file=sys.stderr)
        imported = 0
    if imported:
        print(f"{imported} tag(s) imported from tags.json (shared by all servers).")
    bot.run(load_token())


if __name__ == "__main__":
    main()
