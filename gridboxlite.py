import discord
from discord.ext import commands
from discord import app_commands
import sqlite3
import time
from dotenv import load_dotenv
import os

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN_LITE")

if TOKEN is None:
    raise ValueError("DISCORD_TOKEN_LITE not found. Check your .env file.")

# ------------------------
# CONFIG
# ------------------------

MAX_LEVEL = 25

CARS = {
    "Toyota Corolla": {
        "price": 1000,
        "bonus": 1
    },

    "Mazda MX-5": {
        "price": 5000,
        "bonus": 2
    },

    "Toyota GR86": {
        "price": 12000,
        "bonus": 4
    },

    "Nissan 370Z": {
        "price": 25000,
        "bonus": 7
    },

    "Toyota Supra MK5": {
        "price": 50000,
        "bonus": 10
    },
}

# ------------------------
# DISCORD SETUP
# ------------------------

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)

# ------------------------
# DATABASE
# ------------------------

db = sqlite3.connect(
    "gridbox_lite.db",
    check_same_thread=False
)
c = db.cursor()

c.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    credits INTEGER DEFAULT 0,
    xp INTEGER DEFAULT 0,
    level INTEGER DEFAULT 1,
    last_daily INTEGER DEFAULT 0,
    last_message INTEGER DEFAULT 0
)
""")

c.execute("""
CREATE TABLE IF NOT EXISTS garage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    car_name TEXT
)
""")

db.commit()

# ------------------------
# PROGRESSION
# ------------------------

def xp_for_level(level):

    xp_table = {
        1: 0,
        2: 25,
        3: 50,
        4: 100,
        5: 150,
        10: 750,
        15: 2000,
        20: 5000,
        25: 10000
    }

    if level in xp_table:
        return xp_table[level]

    lower = max(k for k in xp_table if k < level)   
    upper = min(k for k in xp_table if k > level)

    lower_xp = xp_table[lower]
    upper_xp = xp_table[upper]

    if upper == lower:
        return xp_table[lower]

    progress = (level - lower) / (upper - lower)

    return int(
        lower_xp + (upper_xp - lower_xp) * progress
    )

def get_level_from_xp(xp):
    level = 1
    while level < MAX_LEVEL and xp >= xp_for_level(level + 1):
        level += 1
    return level

def get_rank(level):
    if level >= 25:
        return "Podium Racer"
    elif level >= 15:
        return "Pro Racer"
    elif level >= 10:
        return "Semi-Pro Racer"
    elif level >= 5:
        return "Amateur Racer"
    else:
        return "Rookie Racer"

def get_garage_value(user_id):
    c.execute("SELECT car_name FROM garage WHERE user_id=?", (user_id,))
    cars = c.fetchall()

    total = 0
    for (name,) in cars:
        if name in CARS:
            total += CARS[name]["price"]
    return total

def get_garage_bonus(user_id):

    c.execute(
        "SELECT car_name FROM garage WHERE user_id=?",
        (user_id,)
    )

    cars = c.fetchall()

    total_bonus = 0

    for (name,) in cars:

        if name in CARS:

            total_bonus += CARS[name]["bonus"]

    return total_bonus

# ------------------------
# EVENTS
# ------------------------

@bot.event
async def on_ready():
    print(f"{bot.user} online (LITE MODE)")
    await bot.tree.sync()

@bot.event
async def on_message(message):
    if message.author.bot:
        return

    if len(message.content) < 5:
        return

    user = message.author.id
    now = int(time.time())

    c.execute("INSERT OR IGNORE INTO users(user_id) VALUES(?)", (user,))
    c.execute("SELECT last_message FROM users WHERE user_id=?", (user,))
    last = c.fetchone()[0]

    # 10s cooldown (faster than full version)
    if now - last < 10:
        return

    xp_gain = 25

    car_bonus = get_garage_bonus(user)

    credit_gain = 25 + car_bonus

    c.execute("""
        UPDATE users
        SET xp = xp + ?, credits = credits + ?, last_message = ?
        WHERE user_id=?
    """, (xp_gain, credit_gain, now, user))

    db.commit()

    # level update
    c.execute("SELECT xp, level FROM users WHERE user_id=?", (user,))
    xp, old_level = c.fetchone()

    new_level = get_level_from_xp(xp)

    if new_level > old_level:
        c.execute("UPDATE users SET level=? WHERE user_id=?", (new_level, user))
        db.commit()

        try:
            await message.channel.send(
                f"🎉 Level Up! {message.author.mention} reached Level {new_level} ({get_rank(new_level)})"
            )
        except:
            pass

    await bot.process_commands(message)

# ------------------------
# COMMANDS
# ------------------------

@bot.tree.command(name="help")
async def help_command(interaction: discord.Interaction):

    await interaction.response.send_message(
        """
## 🏁 Gridbox Lite Help

### General
`/overview` — View your profile
`/daily` — Claim daily credits
`/leaderboard` — View top players
### Progression
— Messages earn XP + credits
### Cars
`/dealership` — View available cars
`/buy` — Buy a car
`/sell` — Sell a car
`/garage` — View your garage
### Admin
`/adjust` — Adjust credits and XP
"""
    )

@bot.tree.command(name="overview")
async def overview(interaction: discord.Interaction):
    user = interaction.user.id

    c.execute("INSERT OR IGNORE INTO users(user_id) VALUES(?)", (user,))
    c.execute("SELECT credits, xp, level FROM users WHERE user_id=?", (user,))
    credits, xp, level = c.fetchone()

    garage_value = get_garage_value(user)
    net = credits + garage_value
    bonus = get_garage_bonus(user)

    next_xp = xp_for_level(level + 1) if level < MAX_LEVEL else "MAX"

    await interaction.response.send_message(f"""
### 🏁 Gridbox Lite Overview

**Credits:** ${credits:,}
**Garage Value:** ${garage_value:,}
**Car Bonus:** +${bonus}/message
**Net Worth:** ${net:,}

**Level:** {level}/{MAX_LEVEL}
**Rank:** {get_rank(level)}
**XP:** {xp:,}
**Next Level:** {next_xp}
""")

@bot.tree.command(name="daily")
async def daily(interaction: discord.Interaction):
    user = interaction.user.id
    now = int(time.time())

    c.execute("SELECT last_daily FROM users WHERE user_id=?", (user,))
    result = c.fetchone()

    if result is None:
        c.execute("INSERT INTO users(user_id) VALUES(?)", (user,))
        last = 0
    else:
        last = result[0]

    if now - last < 86400:
        await interaction.response.send_message("You already claimed daily.")
        return

    reward = 1000

    c.execute("""
        UPDATE users
        SET credits = credits + ?, last_daily = ?
        WHERE user_id=?
    """, (reward, now, user))

    db.commit()

    await interaction.response.send_message(f"You received ${reward:,}!")

@bot.tree.command(name="dealership")
async def dealership(interaction: discord.Interaction):
    text = "🚗 Gridbox Lite Dealership\n\n"

    for car, data in CARS.items():
        text += f"{car} — ${data['price']:,}\n"

    await interaction.response.send_message(text)

@bot.tree.command(name="buy")
async def buy(interaction: discord.Interaction, car_name: str):
    user = interaction.user.id

    if car_name not in CARS:
        await interaction.response.send_message("Car not found.")
        return

    price = CARS[car_name]["price"]

    c.execute(
    "INSERT OR IGNORE INTO users(user_id) VALUES(?)",
    (user,)
    )

    c.execute("SELECT credits FROM users WHERE user_id=?", (user,))
    credits = c.fetchone()[0]

    if credits < price:
        await interaction.response.send_message("Not enough credits.")
        return

    c.execute("UPDATE users SET credits = credits - ? WHERE user_id=?", (price, user))
    c.execute("INSERT INTO garage(user_id, car_name) VALUES (?,?)", (user, car_name))

    db.commit()

    await interaction.response.send_message(f"You bought {car_name}!")

@bot.tree.command(name="sell")
@app_commands.describe(car_name="Enter the car to sell")
async def sell(
    interaction: discord.Interaction,
    car_name: str
):

    user = interaction.user.id

    # ------------------------
    # Get User Cars
    # ------------------------

    c.execute(
        "SELECT car_name FROM garage WHERE user_id=?",
        (user,)
    )

    cars = c.fetchall()

    # ------------------------
    # Find Matching Car
    # ------------------------

    owned_car = None

    for (name,) in cars:
        if car_name.lower() in name.lower():
            owned_car = name
            break

    if not owned_car:
        await interaction.response.send_message(
            "You don't own that car."
        )
        return

    # ------------------------
    # Validate Car
    # ------------------------

    if owned_car not in CARS:
        await interaction.response.send_message(
            "Car data not found."
        )
        return

    price = CARS[owned_car]["price"]

    # ------------------------
    # Calculate Sell Price
    # ------------------------

    sell_price = int(price * 0.9)  # 90% of original price

    # ------------------------
    # Remove Car
    # ------------------------

    c.execute(
        """
        DELETE FROM garage
        WHERE id = (
        SELECT id
        FROM garage
        WHERE user_id=? AND car_name=?
        LIMIT 1
        )
        """,
        (
            user,
            owned_car
        )
    )

    # ------------------------
    # Add Credits
    # ------------------------

    c.execute(
        """
        UPDATE users
        SET credits = credits + ?
        WHERE user_id=?
        """,
        (
            sell_price,
            user
        )
    )

    db.commit()

    # ------------------------
    # Response
    # ------------------------

    await interaction.response.send_message(
        f"💸 Sold **{owned_car}** for ${sell_price:,}"
    )

@bot.tree.command(name="garage")
async def garage(interaction: discord.Interaction):
    user = interaction.user.id

    c.execute("SELECT car_name FROM garage WHERE user_id=?", (user,))
    cars = c.fetchall()

    if not cars:
        await interaction.response.send_message("Garage is empty.")
        return

    text = ""
    total = 0

    for (name,) in cars:
        if name in CARS:
            price = CARS[name]["price"]
            total += price
            text += f"{name} (${price:,})\n"

    await interaction.response.send_message(
        f"🚗 Your Garage (Value: ${total:,})\n\n{text}"
    )

@bot.tree.command(name="leaderboard")
async def leaderboard(interaction: discord.Interaction):

    # ------------------------
    # Prevent Interaction Timeout
    # ------------------------

    await interaction.response.defer()

    # ------------------------
    # Get Top Users
    # ------------------------

    c.execute("""
        SELECT user_id, xp, level
        FROM users
        ORDER BY xp DESC
        LIMIT 10
    """)

    rows = c.fetchall()

    text = ""

    # ------------------------
    # Build Leaderboard
    # ------------------------

    for i, (uid, xp, lvl) in enumerate(rows, start=1):

        try:
            member = await interaction.guild.fetch_member(uid)
            name = member.display_name

        except:
            try:
                user = await bot.fetch_user(uid)
                name = user.name
            except:
                name = f"User {uid}"

        text += f"{i}. {name} (Lv {lvl}, {xp:,} XP)\n"

    # ------------------------
    # Send Result
    # ------------------------

    await interaction.followup.send(
        f"🏆 Gridbox Lite Leaderboard\n\n{text}"
    )

@bot.tree.command(name="adjust")
async def adjust(
    interaction: discord.Interaction,
    member: discord.Member,
    credits: int = 0,
    xp: int = 0
):

    # ------------------------
    # Permission Check
    # ------------------------

    if not interaction.user.guild_permissions.manage_guild:
        await interaction.response.send_message(
            "You need Manage Server permission.",
            ephemeral=True
        )
        return

    user = member.id

    # ------------------------
    # Ensure User Exists
    # ------------------------

    c.execute(
        "INSERT OR IGNORE INTO users(user_id) VALUES(?)",
        (user,)
    )

    # ------------------------
    # Adjust Credits + XP
    # ------------------------

    c.execute(
        """
        UPDATE users
        SET credits = credits + ?,
            xp = xp + ?
        WHERE user_id=?
        """,
        (credits, xp, user)
    )

    db.commit()

    # ------------------------
    # Prevent Negatives
    # ------------------------

    c.execute(
        """
        UPDATE users
        SET credits = MAX(credits, 0),
            xp = MAX(xp, 0)
        WHERE user_id=?
        """,
        (user,)
    )

    db.commit()

    # ------------------------
    # Recalculate Level
    # ------------------------

    c.execute(
        "SELECT xp FROM users WHERE user_id=?",
        (user,)
    )

    total_xp = c.fetchone()[0]

    new_level = get_level_from_xp(total_xp)

    if new_level > MAX_LEVEL:
        new_level = MAX_LEVEL

    c.execute(
        """
        UPDATE users
        SET level=?
        WHERE user_id=?
        """,
        (new_level, user)
    )

    db.commit()

    # ------------------------
    # Response
    # ------------------------

    await interaction.response.send_message(
        f"""
Adjusted {member.display_name}

Credits: {credits:+,}
XP: {xp:+,}

New Level: {new_level}
Rank: {get_rank(new_level)}
"""
    )

# ------------------------
# RUN
# ------------------------

bot.run(TOKEN)