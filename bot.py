import os
import discord
from discord.ext import commands
from dotenv import load_dotenv
from contexto_game import WordEngine, GameManager

load_dotenv()
TOKEN = os.getenv('DISCORD_TOKEN')

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix='!', intents=intents, help_command=None)

engine = WordEngine()
manager = GameManager(engine)

VOCAB_SIZE = len(engine.words)


def rank_bar(rank, width=12):
    ratio = 1.0 - (rank / VOCAB_SIZE)
    filled = max(1, round(ratio * width))
    empty = width - filled
    bar = '█' * filled + '░' * empty
    pct = ratio * 100
    if pct >= 99.9:
        emoji = '👑'
    elif pct >= 99:
        emoji = '🔥'
    elif pct >= 95:
        emoji = '🟢'
    elif pct >= 80:
        emoji = '🟡'
    elif pct >= 60:
        emoji = '🟠'
    else:
        emoji = '🔴'
    return f'{bar} `#{rank:,}/{VOCAB_SIZE:,}` {emoji}'


def game_embed(game):
    desc = f'**Target word**: `{game.target_word}`\n**Guesses**: {len(game.guesses)}'
    if game.guesses:
        best = game.best_rank()
        desc += f'\n**Best rank**: #{best:,}'
    embed = discord.Embed(
        title='🎯 Contexto',
        description=desc,
        color=0x5865F2,
    )
    return embed


@bot.event
async def on_ready():
    print(f'{bot.user} is ready!')


@bot.command(name='contexto', aliases=['ct'])
async def contexto(ctx, *, arg=None):
    if arg == 'status':
        game = manager.get_game(ctx.channel.id)
        if not game:
            await ctx.send('No active game.')
            return
        embed = game_embed(game)
        await ctx.send(embed=embed)
        return

    if manager.has_active_game(ctx.channel.id):
        await ctx.send('A game is already in progress! Use `!guess <word>` or `!end`.')
        return

    game = manager.start_game(ctx.channel.id, ctx.author.id)
    if not game:
        await ctx.send('Could not start a game.')
        return

    top = engine.get_top_nearby(game.target_word, n=3)
    hint_words = ', '.join(f'`{w}`' for w, _ in top)

    embed = discord.Embed(
        title='🎯 Contexto Started!',
        description=(
            f'A new Contexto game has begun!\n\n'
            f'Guess the secret word using `!guess <word>`.\n'
            f'The lower the rank, the closer you are!\n\n'
            f'**Hint**: The target is related to: {hint_words}'
        ),
        color=0x5865F2,
    )
    embed.set_footer(text=f'Word list: {VOCAB_SIZE:,} words')
    await ctx.send(embed=embed)


@bot.command(name='guess')
async def guess(ctx, *, word=None):
    if not word:
        await ctx.send('Usage: `!guess <word>`')
        return

    game = manager.get_game(ctx.channel.id)
    if not game:
        await ctx.send('No active game! Start one with `!contexto`.')
        return

    if game.is_won():
        await ctx.send(f'The game is already over! The word was `{game.target_word}`.')
        return

    if not engine.is_valid_word(word.lower()):
        await ctx.send(f'`{word}` is not in my word list. Try another word!')
        return

    result = manager.guess(ctx.channel.id, ctx.author.id, word)
    if not result:
        await ctx.send('Something went wrong.')
        return

    if result['hit']:
        emoji = '👑'
        embed = discord.Embed(
            title=f'{emoji} We have a winner!',
            description=(
                f'{ctx.author.mention} guessed the word **{game.target_word}** '
                f'in **{result["guesses"]}** guesses!'
            ),
            color=0x57F287,
        )
        embed.set_footer(text=f'Rank #1 / {VOCAB_SIZE:,} — Perfect!')
        await ctx.send(embed=embed)
        manager.end_game(ctx.channel.id)
        return

    pct = (1.0 - result['rank'] / VOCAB_SIZE) * 100
    mention = ctx.author.mention
    content = (
        f'{mention} guessed `{result["guess"]}`\n'
        f'{rank_bar(result["rank"])}\n'
        f'**Total guesses**: {result["total_guesses"]}'
    )
    await ctx.send(content)


@bot.command(name='hint')
async def hint(ctx):
    game = manager.get_game(ctx.channel.id)
    if not game:
        await ctx.send('No active game!')
        return

    if not game.guesses:
        await ctx.send('No guesses yet. Use `!guess <word>` to start!')
        return

    sorted_guesses = sorted(game.guesses, key=lambda g: g['rank'])
    top5 = sorted_guesses[:5]

    lines = []
    for g in top5:
        user = bot.get_user(g['user_id'])
        name = user.display_name if user else f'<@{g["user_id"]}>'
        pct = (1.0 - g['rank'] / VOCAB_SIZE) * 100
        lines.append(f'{rank_bar(g["rank"])} — {name}')

    embed = discord.Embed(
        title='🔍 Contexto — Top Guesses',
        description='\n\n'.join(lines) if lines else 'No guesses yet.',
        color=0xFEE75C,
    )
    embed.set_footer(text=f'Target is {len(game.target_word)} letters')
    await ctx.send(embed=embed)


@bot.command(name='end')
async def end(ctx):
    game = manager.end_game(ctx.channel.id)
    if not game:
        await ctx.send('No active game to end.')
        return

    embed = discord.Embed(
        title='Game Over',
        description=f'The word was **{game.target_word}**\nTotal guesses: {len(game.guesses)}',
        color=0xED4245,
    )
    await ctx.send(embed=embed)


@bot.command(name='help')
async def help_cmd(ctx):
    embed = discord.Embed(
        title='🎯 Contexto Bot',
        description='A semantic word-guessing game. Find the secret word!',
        color=0x5865F2,
    )
    embed.add_field(
        name='Commands',
        value=(
            '`!contexto` — Start a new game\n'
            '`!contexto status` — Show current game status\n'
            '`!guess <word>` — Make a guess\n'
            '`!hint` — Show the 5 best guesses so far\n'
            '`!end` — End the current game\n'
            '`!help` — Show this message'
        ),
        inline=False,
    )
    embed.set_footer(text=f'Word list: {VOCAB_SIZE:,} words')
    await ctx.send(embed=embed)


bot.run(TOKEN)
