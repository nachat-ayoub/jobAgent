"""Direct-message-only, owner-only slash commands over Discord's outbound Gateway."""
import time

import discord
from discord import app_commands
from sqlalchemy.orm import Session

from app.discord_bot.messages import command_reply
from app.discord_bot.presentation import ACTION, opportunity_action, command_card, command_view, component_view
from app.applications.workflow import write

COMMANDS = {
    "status": "Show JobAgent connection and workload",
    "jobs": "Show recent relevant opportunities",
    "applications": "Show application pipeline",
    "interviews": "Show the upcoming interview agenda",
    "help": "List available commands",
}


def authorized(interaction, cfg):
    return (str(interaction.user.id) == cfg.user_id and not interaction.user.bot
            and interaction.guild_id is None and interaction.context.dm_channel
            and not interaction.context.private_channel
            and getattr(interaction.channel, "type", None) == discord.ChannelType.private)


class Gateway(discord.Client):
    def __init__(self, worker, cfg):
        # Slash commands are interactions, not message content. No privileged intents.
        super().__init__(intents=discord.Intents.none(), allowed_mentions=discord.AllowedMentions.none())
        self.worker, self.config = worker, cfg
        self.tree = app_commands.CommandTree(
            self, allowed_contexts=app_commands.AppCommandContext(guild=False, dm_channel=True, private_channel=False),
            allowed_installs=app_commands.AppInstallationType(guild=True, user=False),
        )
        self.registered = False
        for name, description in COMMANDS.items():
            self.tree.add_command(app_commands.Command(name=name, description=description,
                                                       callback=self.handler(name)))

    def handler(self, name):
        async def command(interaction: discord.Interaction):
            await self.answer(interaction, name)
        return command

    async def answer(self, interaction, name):
        cfg = self.config
        try:
            permitted = (name in COMMANDS and cfg.enabled and cfg == self.worker.config()
                         and authorized(interaction, cfg))
        except Exception:
            permitted = False
        if not permitted:
            await interaction.response.send_message("This private JobAgent command is not available to you.",
                                                    ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
            return
        # Defer within Discord's deadline, then verify current ownership before reading data.
        await interaction.response.defer(ephemeral=True, thinking=True)
        async with self.worker.lock:
            try:
                if cfg != self.worker.config():
                    raise ValueError("changed")
                await self.worker.bot.verify_owner(cfg)
                with Session(self.worker.engine) as db:
                    text = command_reply(db, "/"+name, int(time.time()))
            except Exception:
                text = "JobAgent could not verify this command. Check the local dashboard."
            await interaction.followup.send("JobAgent is running." if name=="status" and text.startswith("JobAgent is running.") else None,
                                            embed=command_card(name,text), view=command_view(name,text), ephemeral=True,
                                            allowed_mentions=discord.AllowedMentions.none())

    async def on_interaction(self, interaction):
        if interaction.type != discord.InteractionType.component:
            return
        custom_id = (interaction.data or {}).get("custom_id")
        if not isinstance(custom_id,str) or not custom_id.startswith("jobagent:"):
            return
        cfg = self.config
        try:
            permitted = (ACTION.fullmatch(custom_id) and cfg.enabled and cfg == self.worker.config()
                         and str(interaction.user.id)==cfg.user_id and not interaction.user.bot
                         and interaction.guild_id is None
                         and getattr(interaction.channel,"type",None)==discord.ChannelType.private
                         and not interaction.context.private_channel and self.user is not None
                         and interaction.message is not None and interaction.message.author.id == self.user.id
                         and (interaction.data or {}).get("component_type")==2)
        except Exception:
            permitted = False
        if not permitted:
            await interaction.response.send_message("This private JobAgent action is not available to you.",
                                                    ephemeral=True,allowed_mentions=discord.AllowedMentions.none())
            return
        await interaction.response.defer(ephemeral=True,thinking=True)
        async with self.worker.lock:
            try:
                if cfg != self.worker.config():
                    raise ValueError("changed")
                await self.worker.bot.verify_owner(cfg)
                if self.worker.state.app_update.active():
                    raise ValueError("update running")
                with write(self.worker.engine) as db:
                    message, card, replacement = opportunity_action(db,cfg,custom_id,int(time.time()))
            except Exception:
                message, card, replacement = "Could not verify or complete that action. Review it in JobAgent.",None,None
            if replacement:
                embed_data, rows = replacement
                try:
                    await interaction.message.edit(embed=discord.Embed.from_dict(embed_data),
                        view=component_view(rows),allowed_mentions=discord.AllowedMentions.none())
                except discord.HTTPException as error:
                    # A definite rejection of loopback links may be retried as an
                    # edit (not a second delivery); local decision is already committed.
                    if error.status == 400:
                        try:
                            await interaction.message.edit(embed=discord.Embed.from_dict(embed_data),
                                view=component_view(rows,local_links=False),allowed_mentions=discord.AllowedMentions.none())
                        except Exception:
                            message += " The original notification could not refresh."
                    else:
                        message += " The original notification could not refresh."
                except Exception:
                    message += " The original notification could not refresh."
            options = {"ephemeral":True,"allowed_mentions":discord.AllowedMentions.none()}
            if card:
                options["embed"] = discord.Embed.from_dict(card)
            await interaction.followup.send(message,**options)

    async def on_ready(self):
        try:
            await self.worker.bot.verify_owner(self.config)
            if self.config != self.worker.config():
                return
            if not self.registered:
                await self.tree.sync()
                self.registered = True
            self.worker.connected, self.worker.checked_owner = True, self.config.owner
            self.worker.error = None
        except Exception:
            self.worker.connected = False
            self.worker.error = "Discord could not verify server ownership or register commands."
            self.worker.retry_at = max(self.worker.retry_at, time.time()+30)
            await self.close()

    async def on_disconnect(self):
        self.worker.connected = False

    async def on_resumed(self):
        await self.on_ready()
