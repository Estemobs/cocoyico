"""Cocoyico — bot Discord de notes (« tags ») par serveur."""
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

# Seul l'intent « contenu des messages » est nécessaire (commandes préfixées
# et saisie du contenu d'un tag) : pas d'intents privilégiés superflus.
intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(
    command_prefix=";",
    intents=intents,
    help_command=None,
    # Un tag ne doit jamais pouvoir notifier @everyone, un rôle ou un membre.
    allowed_mentions=discord.AllowedMentions.none(),
)
store = TagStore(DB_PATH)


def is_moderator(member) -> bool:
    perms = getattr(member, "guild_permissions", None)
    return bool(perms and (perms.manage_messages or perms.administrator))


async def ask(ctx, prompt: str):
    """Demande une saisie à l'auteur de la commande, ou None si délai dépassé."""
    await ctx.send(f"{prompt} *(tapez `annuler` pour abandonner, {ANSWER_TIMEOUT} s)*")

    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel

    try:
        answer = await bot.wait_for("message", check=check, timeout=ANSWER_TIMEOUT)
    except asyncio.TimeoutError:
        await ctx.send("⏱️ Délai dépassé, opération annulée.")
        return None
    if answer.content.strip().lower() == "annuler":
        await ctx.send("Opération annulée.")
        return None
    if answer.content.startswith(bot.command_prefix):
        # The answer is also run as a command; storing it as content is never intended.
        await ctx.send("❌ La réponse ressemble à une commande, opération annulée.")
        return None
    return answer.content


async def ensure_can_modify(ctx, title: str) -> bool:
    if store.get(ctx.guild.id, title) is None:
        await ctx.send(f"❌ Aucun tag « {title} ».")
        return False
    if not store.can_modify(ctx.guild.id, title, ctx.author.id, is_moderator(ctx.author)):
        await ctx.send("❌ Seul l'auteur du tag ou un modérateur (permission *Gérer les messages*) peut le modifier.")
        return False
    return True


@bot.event
async def on_ready():
    print(f"Connecté en tant que {bot.user} — {len(bot.guilds)} serveur(s)")
    await bot.change_presence(activity=discord.Game(name=";help"))


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"❌ Argument manquant : `{error.param.name}`. Voir `;help`.")
    elif isinstance(error, commands.NoPrivateMessage):
        await ctx.send("❌ Cette commande s'utilise sur un serveur.")
    elif isinstance(error, commands.UserInputError):
        await ctx.send("❌ Arguments invalides (guillemet non fermé ?). Voir `;help`.")
    elif isinstance(error, commands.NotOwner):
        await ctx.send("❌ Commande réservée au propriétaire du bot.")
    elif isinstance(error, commands.CommandNotFound):
        return
    else:
        print(f"Erreur dans ;{ctx.command}: {error!r}", file=sys.stderr)
        await ctx.send("❌ Une erreur inattendue est survenue.")


@bot.command()
@commands.guild_only()
async def addtag(ctx, *, title: str):
    if store.get(ctx.guild.id, title) is not None:
        return await ctx.send(f"❌ Le tag « {title} » existe déjà.")
    content = await ask(ctx, f"Contenu du tag « {title} » :")
    if content is None:
        return
    try:
        store.add(ctx.guild.id, title, content, ctx.author.id)
    except TagError as exc:
        return await ctx.send(f"❌ {exc}")
    await ctx.send(f"✅ Tag « {title} » créé.")


@bot.command()
@commands.guild_only()
async def removetag(ctx, *, title: str):
    if not await ensure_can_modify(ctx, title):
        return
    try:
        store.remove(ctx.guild.id, title)
    except TagError as exc:
        return await ctx.send(f"❌ {exc}")
    await ctx.send(f"🗑️ Tag « {title} » supprimé.")


@bot.command()
@commands.guild_only()
async def tagedit(ctx, *, title: str):
    if not await ensure_can_modify(ctx, title):
        return
    content = await ask(ctx, f"Nouveau contenu du tag « {title} » :")
    if content is None:
        return
    # The tag or the user's rights may have changed during the wait.
    if not await ensure_can_modify(ctx, title):
        return
    try:
        store.edit(ctx.guild.id, title, content, ctx.author.id)
    except TagError as exc:
        return await ctx.send(f"❌ {exc}")
    await ctx.send(f"✅ Tag « {title} » modifié.")


@bot.command()
@commands.guild_only()
async def tagrename(ctx, old_title: str, *, new_title: str):
    if not await ensure_can_modify(ctx, old_title):
        return
    try:
        store.rename(ctx.guild.id, old_title, new_title, ctx.author.id)
    except TagError as exc:
        return await ctx.send(f"❌ {exc}")
    await ctx.send(f"✅ Tag « {old_title} » renommé en « {new_title} ».")


@bot.command()
@commands.guild_only()
async def tag(ctx, *, title: str):
    row = store.get(ctx.guild.id, title)
    if row is None:
        return await ctx.send(f"❌ Aucun tag « {title} ». Voir `;taglist`.")
    if not row["content"].strip():
        return await ctx.send(f"❌ Le tag « {title} » est vide.")
    await ctx.send(row["content"])


@bot.command()
@commands.guild_only()
async def taglist(ctx):
    titles = store.list_titles(ctx.guild.id)
    if not titles:
        return await ctx.send("Aucun tag sur ce serveur. Créez-en un avec `;addtag <titre>`.")
    pages = paginate([f"• {t}" for t in titles])
    for number, page in enumerate(pages, start=1):
        title = f"Tags ({len(titles)})" + (f" — page {number}/{len(pages)}" if len(pages) > 1 else "")
        embed = discord.Embed(title=title, description=page, color=discord.Color.green())
        embed.set_thumbnail(url=THUMBNAIL)
        await ctx.send(embed=embed)


@bot.command()
@commands.is_owner()
async def server_list(ctx):
    """Réservée au propriétaire du bot : la liste des serveurs n'a pas à être publique."""
    names = [f"• {g.name} ({g.member_count} membres)" for g in bot.guilds]
    if not names:
        return await ctx.send("Le bot n'est sur aucun serveur.")
    for page in paginate(names):
        await ctx.send(embed=discord.Embed(title="Serveurs", description=page, color=discord.Color.blue()))


@bot.command(name="help")
async def help_command(ctx):
    embed = discord.Embed(title="Commandes", color=discord.Color.green())
    embed.set_thumbnail(url=THUMBNAIL)
    for name, value in [
        ("tag <titre>", "Affiche le contenu d'un tag."),
        ("taglist", "Liste les tags du serveur."),
        ("addtag <titre>", "Crée un tag (le bot demande ensuite le contenu)."),
        ("tagedit <titre>", "Modifie le contenu d'un tag (auteur ou modérateur)."),
        ("tagrename <ancien> <nouveau>", "Renomme un tag (auteur ou modérateur)."),
        ("removetag <titre>", "Supprime un tag (auteur ou modérateur)."),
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
        sys.exit(f"Token introuvable (variable COCOYICO_TOKEN ou secrets.json) : {exc}")


def main():
    try:
        imported = store.import_legacy_json(LEGACY_JSON)
    except TagError as exc:
        print(f"ATTENTION : {exc} — le fichier est laissé en place.", file=sys.stderr)
        imported = 0
    if imported:
        print(f"{imported} tag(s) importé(s) depuis tags.json (communs à tous les serveurs).")
    bot.run(load_token())


if __name__ == "__main__":
    main()
