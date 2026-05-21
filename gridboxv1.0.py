import discord
from discord.ext import commands
from discord import app_commands
import sqlite3
import time
import random
from datetime import datetime, UTC, timedelta
from dotenv import load_dotenv
import os
import asyncio

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")

RANK_ROLES = {
    1: "Rookie Racer",   # Rookie Racer
    5: "Amateur Racer",   # Amateur Racer
    10: "Semi-Pro Racer",   # Semi-Pro Racer
    25: "Pro Racer",   # Pro Racer
    50: "Podium Racer",   # Podium Racer
    75: "Champion Racer",   # Champion Racer
    100: "Legend Racer",   # Legend Racer
}

CARS = {

    "Toyota": {

        "Corolla": {
            "price": 30000,
            "multiplier": 0.1
        },

        "GR86": {
            "price": 40000,
            "multiplier": 0.2
        },

        "Supra MK5": {
            "price": 60000,
            "multiplier": 0.35
        },

        "GT-One": {
            "price": 2500000,
            "multiplier": 1.2
        },

        "Toyota 7": {
            "price": 15000000,
            "multiplier": 2.2
        }
    },

    "BMW": {

        "3 Series": {
            "price": 35000,
            "multiplier": 0.1
        },

        "M4 G82": {
            "price": 75000,
            "multiplier": 0.3
        },

        "M3 E46": {
            "price": 40000,
            "multiplier": 0.2
        },

        "M3 E92 GTS": {
            "price": 90000,
            "multiplier": 0.45
        },

        "M3 E30": {
            "price": 150000,
            "multiplier": 0.7
        }
    },

    "Nissan": {
        "Sentra": {
            "price": 25000,
            "multiplier": 0.1
        },

        "370Z": {
            "price": 35000,
            "multiplier": 0.2
        },

        "GT-R R35": {
            "price": 80000,
            "multiplier": 0.4
        },

        "GT-R R34": {
            "price": 120000,
            "multiplier": 0.6
        },

        "Skyline GTR R32": {
            "price": 200000,
            "multiplier": 0.85
        }
    },

    "Ferrari": {
        "Portofino": {
            "price": 215000,
            "multiplier": 0.6
        },

        "F8 Tributo": {
            "price": 280000,
            "multiplier": 0.8
        },

        "488 Pista": {
            "price": 330000,
            "multiplier": 1.0
        },

        "LaFerrari": {
            "price": 1500000,
            "multiplier": 1.8
        }
    }

}

# ------------------------
# Discord Setup
# ------------------------

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)

# ------------------------
# Database
# ------------------------

db = sqlite3.connect(
    "gridbox.db",
    check_same_thread=False
)
c = db.cursor()

# Users table
c.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    credits REAL DEFAULT 0,
    xp REAL DEFAULT 0,
    level INTEGER DEFAULT 1,
    last_daily INTEGER DEFAULT 0,
    last_paid_message INTEGER DEFAULT 0
)
""")

try:
    c.execute("ALTER TABLE users ADD COLUMN xp REAL DEFAULT 0")
except:
    pass

try:
    c.execute("ALTER TABLE users ADD COLUMN level INTEGER DEFAULT 1")
except:
    pass

# Garage table
c.execute("""
CREATE TABLE IF NOT EXISTS garage (
    car_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    car_name TEXT
)
""")

db.commit()

c.execute("""
CREATE TABLE IF NOT EXISTS dealership (
    date TEXT,
    car_name TEXT
)
""")
db.commit()


# ------------------------
# Helper Functions
# ------------------------

def get_car_count(user_id):
    c.execute(
        "SELECT COUNT(*) FROM garage WHERE user_id=?",
        (user_id,)
    )
    return c.fetchone()[0]


def get_multiplier(user_id):

    c.execute(
        """
        SELECT car_name
        FROM garage
        WHERE user_id=?
        """,
        (user_id,)
    )

    cars = c.fetchall()

    if not cars:
        return 1.0

    total_multiplier = 1.0

    for (car_name,) in cars:

        brand, model, data = get_car(car_name)

        if data:
            total_multiplier += data["multiplier"]

    return total_multiplier  

def xp_for_level(level):

    xp_table = {
        1:0,
        2:50,
        3:100,
        4:150,
        5:200,
        6:300,
        7:400,
        8:500,
        9:750,
        10:1000,

        20:5000,
        30:15000,
        40:35000,
        50:75000,

        60:150000,
        70:300000,
        80:500000,
        90:750000,
        100:1000000
    }

    if level in xp_table:
        return xp_table[level]

    # fill gaps using rounded interpolation
    lower_levels = [k for k in xp_table if k < level]
    upper_levels = [k for k in xp_table if k > level]

    lower = max(lower_levels) if lower_levels else level
    upper = min(upper_levels) if upper_levels else level

    lower_xp = xp_table[lower]
    upper_xp = xp_table[upper]

    if upper == lower:
        return xp_table[lower]
    progress = (level-lower)/(upper-lower)

    raw = lower_xp + (upper_xp-lower_xp)*progress

    # round to nearest 50,100,1000 milestone
    if raw < 1000:
        return round(raw/50)*50
    elif raw < 100000:
        return round(raw/500)*500
    else:
        return round(raw/5000)*5000

async def check_level_up(
    member,
    channel,
    xp_gain=0
):

    user_id = member.id

    # Get current XP + level
    c.execute(
        """
        SELECT xp, level
        FROM users
        WHERE user_id=?
        """,
        (user_id,)
    )

    result = c.fetchone()

    if not result:
        return

    xp, old_level = result

    # Calculate level
    new_level = 1

    while (
        new_level < 100
        and xp >= xp_for_level(new_level + 1)
    ):
        new_level += 1

    # Save XP + level
    c.execute(
        """
        UPDATE users
        SET xp=?, level=?
        WHERE user_id=?
        """,
        (
            xp,
            new_level,
            user_id
        )
    )

    db.commit()

    # Level up
    if new_level > old_level:

        print(
            f"{member} leveled up "
            f"{old_level} -> {new_level}"
        )

        # Update rank roles
        await update_rank_roles(
            member,
            new_level
        )

        # Level-up message
        await channel.send(
            f"🎉 Congratulations "
            f"{member.mention}! "
            f"You reached Level {new_level}!"
        )

def get_rank(level):

    if level >= 100:
        return "Legend Racer"
    elif level >= 75:
        return "Champion Racer"
    elif level >= 50:
        return "Podium Racer"
    elif level >= 25:
        return "Pro Racer"
    elif level >= 10:
        return "Semi-Pro Racer"
    elif level >= 5:
        return "Amateur Racer"
    else:
        return "Rookie Racer"
    
async def update_rank_roles(member, level):

    try:

        print(
            f"Updating roles for {member} at level {level}"
        )

        # All possible rank role names
        all_rank_names = list(
            RANK_ROLES.values()
        )

        # Remove old Gridbox rank roles
        for role in member.roles:

            if role.name in all_rank_names:

                await member.remove_roles(role)

                print(
                    f"Removed role: {role.name}"
                )

        # Find highest unlocked rank
        highest_role = None

        for required_level, role_name in sorted(
            RANK_ROLES.items()
        ):

            if level >= required_level:
                highest_role = role_name

        print(
            f"Highest eligible role: {highest_role}"
        )

        # No valid role
        if not highest_role:
            return

        # Find role by NAME
        role = discord.utils.get(
            member.guild.roles,
            name=highest_role
        )

        # Role exists
        if role:

            await member.add_roles(role)

            print(
                f"Successfully gave role: {role.name}"
            )

        else:

            print(
                f"Role not found in server: {highest_role}"
            )

    except Exception as e:

        print(
            f"Role update error: {e}"
        )

def get_car(full_name: str):
    for brand, models in CARS.items():
        for model, data in models.items():
            if f"{brand} {model}".lower() == full_name.lower():
                return brand, model, data
    return None, None, None

def get_all_cars():
    car_list = []

    for brand, models in CARS.items():
        for model, data in models.items():

            price = data["price"]

            # Assign weights (lower = rarer)
            if price < 50000:
                weight = 50
            elif price < 200000:
                weight = 30
            elif price < 1000000:
                weight = 15
            elif price < 5000000:
                weight = 5
            else:
                weight = 1

            car_list.append({
                "name": f"{brand} {model}",
                "price": price,
                "multiplier": data["multiplier"],
                "weight": weight
            })

    return car_list

def generate_dealership():

    today = datetime.now(UTC).date().isoformat()

    # Check if already generated today
    c.execute(
        "SELECT * FROM dealership WHERE date=?",
        (today,)
    )

    if c.fetchall():
        return

    # Clear old dealership
    c.execute("DELETE FROM dealership")

    all_cars = get_all_cars()

    if not all_cars:
        print("No cars found.")
        return

    # High-tier cars
    high_tier = [
        car for car in all_cars
        if car["price"] >= 1000000
    ]

    # Pick 4 weighted cars
    selected = random.choices(
        all_cars,
        weights=[car["weight"] for car in all_cars],
        k=4
    )

    # Add 1 guaranteed high-tier car
    if high_tier:
        selected += random.sample(high_tier, 1)

    # Remove duplicates
    unique = []
    seen = set()

    for car in selected:
        if car["name"] not in seen:
            unique.append(car)
            seen.add(car["name"])

    # Refill if duplicates removed
    while len(unique) < 5:

        new = random.choices(
            all_cars,
            weights=[car["weight"] for car in all_cars],
            k=1
        )[0]

        if new["name"] not in seen:
            unique.append(new)
            seen.add(new["name"])

    selected = unique

    # Save dealership
    for car in selected:

        c.execute(
            "INSERT INTO dealership (date, car_name) VALUES (?, ?)",
            (today, car["name"])
        )

    db.commit()

    print("✅ Dealership generated")

def get_time_until_reset():
    now = datetime.now(UTC)

    # Next midnight UTC
    next_reset = (now + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )

    remaining = next_reset - now

    hours = remaining.seconds // 3600
    minutes = (remaining.seconds % 3600) // 60

    return hours, minutes

async def dealership_loop():

    await bot.wait_until_ready()

    while not bot.is_closed():

        now = datetime.now(UTC)

        # Next midnight UTC
        next_reset = (now + timedelta(days=1)).replace(
            hour=0,
            minute=0,
            second=0,
            microsecond=0
        )

        wait_time = (next_reset - now).total_seconds()

        print(f"⏳ Dealership resets in {int(wait_time)} seconds")

        await asyncio.sleep(wait_time)

        print("🔄 Regenerating dealership...")

        # Clear old dealership
        c.execute("DELETE FROM dealership")
        db.commit()

        # Generate new dealership
        generate_dealership()

        print("✅ Dealership regenerated")

# ------------------------
# Events
# ------------------------

@bot.event
async def on_ready():

    # Generate dealership on startup
    generate_dealership()

    # Start auto-refresh loop ONLY once
    if not hasattr(bot, "dealership_task"):

        bot.dealership_task = asyncio.create_task(
            dealership_loop()
        )

    print(f"{bot.user} online")

    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} commands")

    except Exception as e:
        print(e)

@bot.event
async def on_message(message):

    if message.author.bot:
        return

    if len(message.content) < 8:
        await bot.process_commands(message)
        return

    user = message.author.id

    multiplier = 1.0

    c.execute(
        "INSERT OR IGNORE INTO users(user_id) VALUES(?)",
        (user,)
    )

    c.execute(
        "SELECT last_paid_message FROM users WHERE user_id=?",
        (user,)
    )

    last_time = c.fetchone()[0]
    now = int(time.time())

    # 30 second anti-spam cooldown
    if now - last_time < 30:
        await bot.process_commands(message)
        return
    
    multiplier = get_multiplier(user)

    # Existing credit reward (UNCHANGED)
    credit_reward = 1 * multiplier

    # New XP reward
    xp_reward = 10

    # tiny multiplier influence (optional)
    xp_reward = int(
    xp_reward * min(1.25, (0.9 + (multiplier * 0.02)))
    )
    # Single combined update
    c.execute(
        """
        UPDATE users
        SET credits = credits + ?,
            xp = xp + ?,
            last_paid_message = ?
        WHERE user_id=?
        """,
        (
            credit_reward,
            xp_reward,
            now,
            user
        )
    )

    db.commit()

    await check_level_up(
    message.author,
    message.channel,
    xp_reward
)

    await bot.process_commands(message)

#------------------------
# Commands
#------------------------

@bot.tree.command(name="help")
async def help_command(interaction: discord.Interaction):

    await interaction.response.send_message(
f"""
# 🏁 Gridbox Commands

## 💰 Economy
`/overview` — View your stats  
`/daily` — Claim daily credits  

## 🚗 Cars
`/dealership` — View today's cars  
`/buy <car>` — Buy a car  
`/sell <car>` — Sell a car  
`/garage` — View your garage  

## 🏆 Leaderboards
`/leaderboard xp` — XP rankings  
`/leaderboard networth` — Richest players  

## 📈 Progression
- Messages earn XP + credits  
- Cars increase income multiplier  
- Higher levels unlock ranks  

## 🛠️ Admin
`/adjust` — Modify credits/xp  

🏎️ Build your garage. Climb the leaderboard.
"""
    )

@bot.tree.command(name="overview")
async def balance(interaction):

    user = interaction.user.id

    c.execute(
        "INSERT OR IGNORE INTO users(user_id) VALUES(?)",
        (user,)
    )

    c.execute(
        """
        SELECT credits, xp, level
        FROM users
        WHERE user_id=?
        """,
        (user,)
    )

    cash, xp, level = c.fetchone()
    rank = get_rank(level)


    c.execute(
        """
        SELECT car_name
        FROM garage
        WHERE user_id=?
        """,
        (user,)
    )

    cars = c.fetchall()


    garage_value = 0

    for car in cars:

        name = car[0]

        brand, model, data = get_car(name)

        if data:
            garage_value += data["price"]


    net_worth = cash + garage_value

    mult = get_multiplier(user)

    next_level_xp = (
        xp_for_level(level + 1)
        if level < 100 else "MAX"
    )

    await interaction.response.send_message(
f"""
### Overview
**Cash:**
${cash:,.2f}
**Garage Value:**
${garage_value:,.2f}
**Net Worth:**
${net_worth:,.2f}
**Income Multiplier:**
{mult:.2f}x
**Level:**
{level}
**Rank:**
{rank}
**XP:**
{int(xp):,}
**Next Level:**
{next_level_xp}
"""
    )

@bot.tree.command(name="daily")
async def daily(interaction: discord.Interaction):

    user = interaction.user.id
    now = int(time.time())

    # ✅ Ensure user exists
    c.execute(
        """
        INSERT OR IGNORE INTO users
        (user_id, credits, xp, level, last_daily)
        VALUES (?, 0, 0, 1, 0)
        """,
        (user,)
    )

    db.commit()

    # ✅ Get last daily claim
    c.execute(
        "SELECT last_daily FROM users WHERE user_id=?",
        (user,)
    )

    result = c.fetchone()

    # Handles NULL / missing values safely
    last_daily = result[0] or 0 if result else 0

    # 24 hour cooldown
    cooldown = 86400

    # ✅ Still on cooldown
    if now - last_daily < cooldown:

        remaining = cooldown - (now - last_daily)

        hours = remaining // 3600
        minutes = (remaining % 3600) // 60
        seconds = remaining % 60

        await interaction.response.send_message(
            f"⏳ Daily already claimed.\n"
            f"Come back in {hours}h {minutes}m {seconds}s."
        )
        return

    # ✅ Reward amount
    reward = 5000

    try:

        # ✅ Give reward + update cooldown
        c.execute(
            """
            UPDATE users
            SET credits = credits + ?,
                last_daily = ?
            WHERE user_id = ?
            """,
            (reward, now, user)
        )

        db.commit()

        await interaction.response.send_message(
            f"💰 You claimed your daily reward: ${reward:,}"
        )

    except Exception as e:

        db.rollback()

        print(f"/daily error: {e}")

        await interaction.response.send_message(
            "❌ Something went wrong claiming your daily reward."
        )

@bot.tree.command(name="buy")
@app_commands.describe(car="Enter the car to buy (e.g. Toyota Supra MK5)")
async def buy(interaction: discord.Interaction, car: str):

    user = interaction.user.id

    # Find car from CARS
    brand, model, data = get_car(car)

    if not data:
        await interaction.response.send_message("Car not found.")
        return

    full_name = f"{brand} {model}"
    price = data["price"]

    # Check if car is in today's dealership
    from datetime import datetime
    today = datetime.now(UTC).date().isoformat()

    c.execute(
        "SELECT car_name FROM dealership WHERE date=?",
        (today,)
    )
    available = [row[0] for row in c.fetchall()]

    if full_name not in available:
        await interaction.response.send_message(
            "That car is not available in today's dealership."
        )
        return
    
    c.execute(
    "INSERT OR IGNORE INTO users(user_id) VALUES(?)",
    (user,)
    )

    # Get user credits
    c.execute(
        "SELECT credits FROM users WHERE user_id=?",
        (user,)
    )
    result = c.fetchone()

    if not result:
        await interaction.response.send_message("User not found.")
        return

    credits = result[0]

    if credits < price:
        await interaction.response.send_message(
            f"Not enough credits. You need ${price - credits:,.0f} more."
        )
        return

    # Deduct credits
    c.execute(
        "UPDATE users SET credits = credits - ? WHERE user_id=?",
        (price, user)
    )

    # Add car to garage
    c.execute(
        "INSERT INTO garage (user_id, car_name) VALUES (?, ?)",
        (user, full_name)
    )

    db.commit()

    await interaction.response.send_message(
        f"✅ You bought **{full_name}** for ${price:,.0f}"
    )

@bot.tree.command(name="sell")
@app_commands.describe(car="Enter the car to sell")
async def sell(interaction: discord.Interaction, car: str):

    user = interaction.user.id

    # Get user's cars
    c.execute(
        "SELECT car_name FROM garage WHERE user_id=?",
        (user,)
    )
    cars = c.fetchall()

    # Try to find a matching car (supports partial names)
    owned_car = None

    for (car_name,) in cars:
        if car.lower() in car_name.lower():
            owned_car = car_name
            break

    if not owned_car:
        await interaction.response.send_message("You don't own that car.")
        return

    # Get car data from CARS
    brand, model, data = get_car(owned_car)

    if not data:
        await interaction.response.send_message("Car data not found.")
        return

    price = data["price"]

    # Give money back (you can change % if you want)
    sell_price = int(price * 0.75)

    # Remove from garage
    c.execute(
        "DELETE FROM garage WHERE car_id = (SELECT car_id FROM garage WHERE user_id=? AND car_name=? LIMIT 1)",
        (user, owned_car)
    )

    # Add credits
    c.execute(
        "UPDATE users SET credits = credits + ? WHERE user_id=?",
        (sell_price, user)
    )

    db.commit()

    await interaction.response.send_message(
        f"💸 Sold **{owned_car}** for ${sell_price:,.0f}"
    )

@bot.tree.command(name="garage")
async def garage(interaction: discord.Interaction):

    user = interaction.user.id

    # Get user's cars
    c.execute(
        "SELECT car_name FROM garage WHERE user_id=?",
        (user,)
    )
    cars = c.fetchall()

    if not cars:
        await interaction.response.send_message(
            "🚗 Your Garage\n\nNo cars owned."
        )
        return

    total_value = 0
    total_multiplier = 1.0
    text = ""

    for (car_name,) in cars:

        brand, model, data = get_car(car_name)

        if not data:
            text += f"{car_name} (unknown)\n"
            continue

        price = data["price"]
        multiplier = data.get("multiplier", 0)

        total_value += price
        total_multiplier += multiplier

        text += f"{car_name}\n"

    await interaction.response.send_message(
        f"🚗 Your Garage\n\n"
        f"{text}\n"
        f"💰 Total Value: ${total_value:,.0f}\n"
        f"📈 Multiplier: x{total_multiplier:.2f}"
    )

@bot.tree.command(name="dealership")
async def dealership(interaction: discord.Interaction):

    today = datetime.now(UTC).date().isoformat()

    c.execute(
        "SELECT car_name FROM dealership WHERE date=?",
        (today,)
    )
    cars = c.fetchall()

    if not cars:
        await interaction.response.send_message("No cars available.")
        return

    hours, minutes = get_time_until_reset()

    text = (
    "🚗 Dealership\n"
    f"⏳ Resets in {hours}h {minutes}m\n\n"
)

    for (car_name,) in cars:
        brand, model, data = get_car(car_name)

        if not data:
            continue

        price = data["price"]
        multiplier = 1 + data["multiplier"]

        text += f"{car_name} — ${price:,.0f} | x{multiplier:.2f}\n"

    await interaction.response.send_message(text)

@bot.tree.command(name="leaderboard")
async def leaderboard(
    interaction: discord.Interaction,
    board: str,
    scope: str = "global"
):
    """
    Examples:
    /leaderboard xp
    /leaderboard xp local

    /leaderboard networth
    /leaderboard networth local
    """

    # Prevent timeout
    await interaction.response.defer()

    board = board.lower()
    scope = scope.lower()

    # Valid scopes
    if scope not in ["global", "local"]:

        await interaction.followup.send(
            "Use scope: global or local"
        )
        return

    # Local server member IDs
    local_ids = [
        member.id
        for member in interaction.guild.members
        if not member.bot
    ]



    # ==================================================
    # XP LEADERBOARD
    # ==================================================
    if board == "xp":

        c.execute(
            """
            SELECT user_id, xp, level
            FROM users
            ORDER BY xp DESC
            """
        )

        rows = c.fetchall()

        # Filter local leaderboard
        if scope == "local":

            rows = [
                row for row in rows
                if row[0] in local_ids
            ]

        rows = rows[:10]

        if not rows:

            await interaction.followup.send(
                "No leaderboard data yet."
            )
            return

        medals = ["🥇", "🥈", "🥉"]

        text = ""

        for i, (user_id, xp, level) in enumerate(
            rows,
            start=1
        ):

            try:

                member = await interaction.guild.fetch_member(
                    user_id
                )

                name = member.display_name

            except:

                try:

                    user = await bot.fetch_user(user_id)

                    name = user.name

                except:

                    name = f"User {user_id}"

            prefix = (
                medals[i - 1]
                if i <= 3 else f"{i}."
            )

            text += (
                f"{prefix} {name} "
                f"(Lv {level}, {int(xp):,} XP)\n"
            )

        title = (
            "🌍 Global XP Leaderboard"
            if scope == "global"
            else "🏠 Local XP Leaderboard"
        )

        await interaction.followup.send(
            f"{title}\n\n{text}"
        )



    # ==================================================
    # NET WORTH LEADERBOARD
    # ==================================================
    elif board == "networth":

        c.execute(
            """
            SELECT user_id, credits
            FROM users
            """
        )

        users = c.fetchall()

        standings = []

        for user_id, credits in users:

            # Filter local
            if (
                scope == "local"
                and user_id not in local_ids
            ):
                continue

            # Get garage
            c.execute(
                """
                SELECT car_name
                FROM garage
                WHERE user_id=?
                """,
                (user_id,)
            )

            owned_cars = c.fetchall()

            garage_value = 0

            for (car_name,) in owned_cars:

                brand, model, data = get_car(
                    car_name
                )

                if data:
                    garage_value += data["price"]

            net_worth = credits + garage_value

            standings.append(
                (
                    user_id,
                    net_worth
                )
            )

        # Sort descending
        standings.sort(
            key=lambda x: x[1],
            reverse=True
        )

        standings = standings[:10]

        if not standings:

            await interaction.followup.send(
                "No leaderboard data yet."
            )
            return

        medals = ["🥇", "🥈", "🥉"]

        text = ""

        for i, (user_id, worth) in enumerate(
            standings,
            start=1
        ):

            try:

                member = await interaction.guild.fetch_member(
                    user_id
                )

                name = member.display_name

            except:

                try:

                    user = await bot.fetch_user(user_id)

                    name = user.name

                except:

                    name = f"User {user_id}"

            prefix = (
                medals[i - 1]
                if i <= 3 else f"{i}."
            )

            text += (
                f"{prefix} {name} "
                f"(${worth:,.0f})\n"
            )

        title = (
            "🌍 Global Net Worth Leaderboard"
            if scope == "global"
            else "🏠 Local Net Worth Leaderboard"
        )

        await interaction.followup.send(
            f"{title}\n\n{text}"
        )



    # ==================================================
    # INVALID OPTION
    # ==================================================
    else:

        await interaction.followup.send(
            "Use:\n"
            "/leaderboard xp\n"
            "/leaderboard networth\n\n"
            "Optional scope:\n"
            "global or local"
        )

@bot.tree.command(name="adjust")
async def adjust(
    interaction: discord.Interaction,
    member: discord.Member,
    credits: float = 0.0,
    xp: int = 0
    ):

    # --- Permission check ---
    if not interaction.user.guild_permissions.manage_guild:
        await interaction.response.send_message(
        "Not authorized.",
        ephemeral=True
        )
        return

    user_id = member.id

    # ensure user exists
    c.execute(
        "INSERT OR IGNORE INTO users(user_id) VALUES(?)",
        (user_id,)
    )

    # update credits and xp
    c.execute(
    """
    UPDATE users
    SET credits = credits + ?,
    xp = xp + ?
    WHERE user_id=?
    """,
    (credits,
    xp,
    user_id
    )
    )

    db.commit()

    # prevent negative balances/xp
    c.execute(
        """
        UPDATE users
        SET credits = MAX(credits,0),
            xp = MAX(xp,0)
        WHERE user_id=?
        """,
        (user_id,)
    )

    db.commit()

    # recalculate level after xp change
    c.execute(
        "SELECT xp FROM users WHERE user_id=?",
        (user_id,)
    )

    total_xp = c.fetchone()[0]

    new_level = 1

    while (
    new_level < 100
    and total_xp >= xp_for_level(new_level + 1)
    ):
        new_level += 1

    c.execute(
        """
        UPDATE users
        SET level=?
        WHERE user_id=?
        """,
        (
            new_level,
            user_id
        )
    )

    db.commit()

    # update rank role
    try:
        await update_rank_roles(
            member,
            new_level
        )
    except:
        pass

    await interaction.response.send_message(
        f"""
    Adjusted {member.display_name}

    Credits: {credits:+,.2f}
    XP: {xp:+,}

New Level: {new_level}
Rank: {get_rank(new_level)}
"""
    )
bot.run(TOKEN)
