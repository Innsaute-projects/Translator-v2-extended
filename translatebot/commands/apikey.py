"""API key commands: /apikey add, list, reset, remove."""

from typing import List, Optional
from urllib.parse import urlparse

import discord
from discord import app_commands

from translatebot.api.keys import ApiKey, normalize_endpoint
from translatebot.bot.core import TranslateBot
from translatebot.commands.helpers import _require_owner, _save_note
from translatebot.config import DEFAULT_KEY_INTERVAL, cfg


# Characters of field text per list message: Discord allows 6,000 per message including title and footer.
_LIST_PAGE_CHARS = 5000


def register(bot: TranslateBot) -> None:
    """Add the /apikey group (add, list, reset, remove) to bot.tree."""
    # --- /apikey ---

    apikey_group = app_commands.Group(
        name="apikey", description="Owner utility. Manage the translation API keys.",
        default_permissions=discord.Permissions(administrator=True),
    )

    async def key_name_autocomplete(interaction: discord.Interaction, current: str) -> List[app_commands.Choice[str]]:
        """Up to 25 key names containing what the user typed."""
        names = [key.name for key in bot.keys.keys if current.lower() in key.name.lower()]
        return [app_commands.Choice(name=name, value=name) for name in names[:25]]

    @apikey_group.command(name="add", description="Add an API key with its own URL and model.")
    @app_commands.describe(
        url="API base URL, e.g. https://openrouter.ai/api/v1",
        key="The API key (leave out for keyless endpoints)",
        model="Model name on this provider",
        interval=f"Seconds this key waits after each call before the next (default {DEFAULT_KEY_INTERVAL:g})",
        name="Optional label (default: key1, key2, …)",
    )
    async def apikey_add(
        interaction: discord.Interaction, url: str, model: str, key: str = "",
        interval: app_commands.Range[float, 0, 3600] = DEFAULT_KEY_INTERVAL, name: Optional[str] = None,
    ):
        if not await _require_owner(interaction, "manage API keys"):
            return
        name = (name or "").strip() or bot.keys.next_name()
        if not url.strip().startswith(("http://", "https://")):
            text = "❌ `url` must start with http:// or https://."
        elif bot.keys.get(name):
            text = f"❌ A key named `{name}` already exists. Remove it first or pick another name."
        else:
            api_key = ApiKey(name, normalize_endpoint(url), key.strip(), model.strip(), interval)
            bot.keys.add(api_key)
            await bot.api.keys_changed()
            text = f"✅ Added `{name}`: `{api_key.model}` at `{urlparse(api_key.url).netloc}`, waiting {interval:g}s between calls."
            text += _save_note(bot.keys)
        await interaction.response.send_message(text, ephemeral=True)

    @apikey_group.command(name="list", description="Show every API key and its live status.")
    async def apikey_list(interaction: discord.Interaction):
        if not await _require_owner(interaction, "manage API keys"):
            return
        if not bot.keys.keys:
            await interaction.response.send_message("No API keys yet. Add one with `/apikey add`.", ephemeral=True)
            return
        # Discord caps an embed at 25 fields and a message at 6,000 characters in all its embeds, so the list goes
        # out as several messages (one embed each), each kept under the budget.
        footer = f"Calls start at least {cfg.API_CALL_INTERVAL_SECONDS:g}s apart across all keys · counters reset on restart"
        pages: List[List[tuple]] = [[]]
        used = 0
        for api_key in bot.keys.keys:
            lines = [
                f"`{api_key.model}` at `{urlparse(api_key.url).netloc}`",
                f"Key `…{api_key.api_key[-4:]}` · waits {api_key.interval:g}s" if api_key.api_key else f"No key · waits {api_key.interval:g}s",
                f"Calls: {api_key.calls} · failures: {api_key.failures}",
            ]
            if api_key.last_error:
                lines.append(f"Last error: {api_key.last_error}")
            field = (f"{api_key.name} — {api_key.status()}", "\n".join(lines))
            size = len(field[0]) + len(field[1])
            if pages[-1] and (len(pages[-1]) >= 25 or used + size > _LIST_PAGE_CHARS):
                pages.append([])
                used = 0
            pages[-1].append(field)
            used += size
        embeds = []
        for number, fields in enumerate(pages, start=1):
            title = "API keys" if len(pages) == 1 else f"API keys ({number}/{len(pages)})"
            embed = discord.Embed(title=title, color=discord.Color.blurple())
            for name, value in fields:
                embed.add_field(name=name, value=value, inline=False)
            if number == len(pages):
                embed.set_footer(text=footer)
            embeds.append(embed)
        await interaction.response.send_message(embed=embeds[0], ephemeral=True)
        for embed in embeds[1:]:
            await interaction.followup.send(embed=embed, ephemeral=True)

    @apikey_group.command(name="reset", description="Make a cooling-down or disabled key usable again now.")
    @app_commands.describe(name="The key to reset")
    @app_commands.autocomplete(name=key_name_autocomplete)
    async def apikey_reset(interaction: discord.Interaction, name: str):
        if not await _require_owner(interaction, "manage API keys"):
            return
        key = next((k for k in bot.keys.keys if k.name == name), None)
        if key is None:
            text = f"There's no key named `{name}`."
        else:
            key.reset()
            await bot.api.keys_changed()  # wake anything waiting for a usable key
            text = f"✅ API key `{name}` is ready again."
        await interaction.response.send_message(text, ephemeral=True)

    @apikey_group.command(name="remove", description="Remove an API key.")
    @app_commands.describe(name="The key to remove")
    @app_commands.autocomplete(name=key_name_autocomplete)
    async def apikey_remove(interaction: discord.Interaction, name: str):
        if not await _require_owner(interaction, "manage API keys"):
            return
        if bot.keys.remove(name):
            await bot.api.keys_changed()
            text = f"✅ Removed `{name}`." + ("" if bot.keys.keys else "\n-# No keys left: nothing is translated until you add one; messages sent meanwhile are skipped.")
            text += _save_note(bot.keys)
        else:
            text = f"There's no key named `{name}`."
        await interaction.response.send_message(text, ephemeral=True)

    bot.tree.add_command(apikey_group)
