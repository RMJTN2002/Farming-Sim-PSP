# -*- coding: utf-8 -*-
"""
HarvestCraft 2D — Major Overhaul
Seasons, day/night lighting, NPC quests, inventory, cooking, more crops
and animals, and tool upgrades.

COMPATIBILITY NOTE: this targets an old/stripped PSP Python build (the
crash log showed python21.zip). To stay safe, this file deliberately
avoids comprehensions, .format(), enumerate-based tricks, and anything
not already used successfully in the original file. Everything is built
with plain loops, dict/list literals, and string concatenation.
"""
True = 1
False = 0

import psp2d
import pspsnd

# NOTE: no `random` module available on this build (confirmed by the earlier
# crash). All "randomness" below comes from the tiny LCG in _next_rand().

# VIEWPORT & EXPANDED WORLD CONFIGURATION
W, H = 480, 272
WORLD_COLS, WORLD_ROWS = 40, 20
TILE_SIZE = 32
# HUD now needs 5 short lines (day/season/weather, cash/bank, energy/time,
# tool, bag) -- MAP_Y_OFFSET raised again to fit them without clipping.
MAP_Y_OFFSET = 72

SEASONS = ["SPRING", "SUMMER", "FALL", "WINTER"]
SEASON_GRASS_RGB = {
    "SPRING": (100, 195, 85),
    "SUMMER": (70, 150, 60),
    "FALL": (175, 145, 60),
    "WINTER": (220, 228, 232),
}

# name -> {mature_age (days watered needed), seasons (list), cost}
CROP_DATA = {
    "TURNIP": {"mature_age": 2, "seasons": ["SPRING", "FALL"], "cost": 10},
    "CARROT": {"mature_age": 1, "seasons": ["SPRING", "SUMMER"], "cost": 15},
    "MELON": {"mature_age": 5, "seasons": ["SUMMER"], "cost": 25},
    "WHEAT": {"mature_age": 2, "seasons": ["SUMMER", "FALL"], "cost": 8},
    "POTATO": {"mature_age": 3, "seasons": ["FALL", "WINTER"], "cost": 18},
    "CORN": {"mature_age": 4, "seasons": ["SUMMER"], "cost": 30},
}

# Tool name -> crop key, so planting logic is one generic block instead of
# six near-identical elif branches.
SEED_TOOL_TO_CROP = {
    "SEED: TURNIP ($10)": "TURNIP",
    "SEED: CARROT ($15)": "CARROT",
    "SEED: MELON ($25)": "MELON",
    "SEED: WHEAT ($8)": "WHEAT",
    "SEED: POTATO ($18)": "POTATO",
    "SEED: CORN ($30)": "CORN",
}

# Sell price per unit at the house.
ITEM_VALUES = {
    "TURNIP": 15, "CARROT": 12, "MELON": 45,
    "WHEAT": 8, "POTATO": 16, "CORN": 22,
    "EGG": 12, "MILK": 30, "WOOL": 25,
    "VEGGIE STEW": 55, "HEARTY STEW": 60, "CORN BREAD": 65,
}

# Cooking recipes: first one whose ingredients are all in the bag gets made.
RECIPES = [
    {"name": "VEGGIE STEW", "need": {"TURNIP": 1, "CARROT": 1}},
    {"name": "HEARTY STEW", "need": {"POTATO": 1, "WHEAT": 1}},
    {"name": "CORN BREAD", "need": {"CORN": 2}},
]

# Items Mira might ask for, in a fixed order so LCG indexing is stable.
QUEST_ITEM_POOL = ["TURNIP", "CARROT", "MELON", "WHEAT", "POTATO", "CORN", "EGG", "MILK", "WOOL"]

# All item keys that can appear in the bag, in the order they're shown.
BAG_DISPLAY_ORDER = ["TURNIP", "CARROT", "MELON", "WHEAT", "POTATO", "CORN",
                      "EGG", "MILK", "WOOL", "VEGGIE STEW", "HEARTY STEW", "CORN BREAD"]


def C(r, g, b): return psp2d.Color(r, g, b)


def mk_surf(w, h, color):
    img = psp2d.Image(w, h)
    img.clear(color)
    return img


def draw_box(target, x, y, w, h, color):
    box = mk_surf(w, h, color)
    target.blit(box, 0, 0, w, h, x, y, False)


class AudioManager:
    def __init__(self):
        self.sound_cache = {'bgm.mp3'}



    def play_sfx(self, filepath):
        """Safely caches and triggers sound instances using the working .start() method."""
        try:
            if filepath not in self.sound_cache:
                self.sound_cache[filepath] = pspsnd.Sound(filepath)
            snd_obj = self.sound_cache[filepath]
            if snd_obj is not None:
                snd_obj.start()
        except Exception, e:
            pass


class WorldTile:
    def __init__(self):
        self.terrain = "grass"
        self.watered = False
        self.structure = None
        self.crop = None
        self.crop_age = 0
        self.animals = []


class HarvestCraftFluid:
    def __init__(self):
        self.day = 1
        self.money = 120       # cash on hand
        self.bank = 0          # savings, separate from cash
        self.stamina = 40
        self.max_stamina = 40
        self.weather = "SUNNY"
        self.season = "SPRING"

        # Bag of raw/cooked goods. Harvesting fills this instead of paying
        # cash directly -- you choose to sell, cook, or deliver it.
        self.inventory = {}

        # One-time tool upgrades bought from the shopkeeper.
        self.upgrades = {"hoe": False, "can": False, "backpack": False}

        # Stationary NPCs. Mira gives a daily delivery quest; Tobias sells
        # upgrades. Both live at fixed tiles away from the house.
        self.npc = {"tx": 6, "ty": 3, "name": "MIRA",
                     "order_item": "TURNIP", "order_qty": 2, "reward": 60}
        self.shopkeeper = {"tx": 10, "ty": 2, "name": "TOBIAS"}

        # Seed for the built-in LCG (see _next_rand below).
        self._rng_seed = (self.money * 7919 + self.stamina * 104729 + 12345) & 0x7fffffff

        self.px = 80.0
        self.py = 110.0
        self.walk_speed = 3.5

        self.camera_x = 0
        self.camera_y = 0

        self.target_idx_x = 0
        self.target_idx_y = 0

        self.tools = [
            "HOE (TILL)",
            "WATERING CAN",
            "SEED: TURNIP ($10)",
            "SEED: CARROT ($15)",
            "SEED: POTATO ($18)",
            "SEED: WHEAT ($8)",
            "SEED: CORN ($30)",
            "SEED: MELON ($25)",
            "BUILD: PEN ($40)",
            "BUILD: HOUSE ($100)",
            "BUY: CHICKEN ($50)",
            "BUY: COW ($150)",
            "BUY: SHEEP ($120)",
            "FEED ANIMALS ($5)",
            "HARVEST PRODUCE",
            "COOK MEAL",
            "SELL PRODUCE",
            "BANK: DEPOSIT $20",
            "BANK: WITHDRAW $20",
            "TALK / DELIVER",
            "SHOP: HOE UPGRADE ($150)",
            "SHOP: CAN UPGRADE ($150)",
            "SHOP: BACKPACK ($200)",
        ]
        self.current_tool = 0

        self.tool_costs = {
            "HOE (TILL)": 1,
            "WATERING CAN": 1,
            "SEED: TURNIP ($10)": 1,
            "SEED: CARROT ($15)": 1,
            "SEED: POTATO ($18)": 1,
            "SEED: WHEAT ($8)": 1,
            "SEED: CORN ($30)": 1,
            "SEED: MELON ($25)": 1,
            "BUILD: PEN ($40)": 2,
            "BUILD: HOUSE ($100)": 4,
            "BUY: CHICKEN ($50)": 1,
            "BUY: COW ($150)": 1,
            "BUY: SHEEP ($120)": 1,
            "FEED ANIMALS ($5)": 1,
            "HARVEST PRODUCE": 1,
            "COOK MEAL": 1,
            "SELL PRODUCE": 0,
            "BANK: DEPOSIT $20": 0,
            "BANK: WITHDRAW $20": 0,
            "TALK / DELIVER": 0,
            "SHOP: HOE UPGRADE ($150)": 0,
            "SHOP: CAN UPGRADE ($150)": 0,
            "SHOP: BACKPACK ($200)": 0,
        }

        self.map = []
        for x in range(WORLD_COLS):
            column_array = []
            for y in range(WORLD_ROWS):
                column_array.append(WorldTile())
            self.map.append(column_array)

        self.map[2][2].structure = "house"

        # --- TEXTURE PIPELINE ---
        self.tex_grass_day = {}
        self.tex_grass_night = {}
        for i in range(len(SEASONS)):
            season_name = SEASONS[i]
            rgb = SEASON_GRASS_RGB[season_name]
            self.tex_grass_day[season_name] = self.gen_grass_variant(rgb[0], rgb[1], rgb[2], False)
            self.tex_grass_night[season_name] = self.gen_grass_variant(rgb[0], rgb[1], rgb[2], True)

        self.tex_tilled = self.gen_blocky_tilled()
        self.tex_watered = self.gen_blocky_watered()

        self.art_house = self.gen_blocky_house()
        self.art_pen = self.gen_blocky_pen()
        self.art_player = self.gen_blocky_farmer()
        self.art_mira = self.gen_npc_mira()
        self.art_tobias = self.gen_npc_tobias()

        self.art_chicken = self.gen_voxel_chicken()
        self.art_cow = self.gen_voxel_cow()
        self.art_sheep = self.gen_voxel_sheep()

        self.art_sprout = self.gen_crop_stage_0()
        self.art_turnip_med = self.gen_turnip_stage_1()
        self.art_turnip_mat = self.gen_turnip_stage_2()
        self.art_carrot_mat = self.gen_carrot_stage_2()
        self.art_melon_med = self.gen_melon_stage_1()
        self.art_melon_mat = self.gen_melon_stage_2()
        self.art_wheat_mat = self.gen_wheat_stage()
        self.art_potato_mat = self.gen_potato_stage()
        self.art_corn_mat = self.gen_corn_stage()

        try:
            self.font = psp2d.Font("font.png")
        except:
            self.font = None

        # Instantiate audio core engine
        self.audio = AudioManager()

    # ------------------------------------------------------------------
    # RANDOMNESS (no `random` module on this build)
    # ------------------------------------------------------------------
    def _next_rand(self):
        self._rng_seed = (self._rng_seed * 1103515245 + 12345) & 0x7fffffff
        return self._rng_seed

    # ------------------------------------------------------------------
    # ART GENERATION
    # ------------------------------------------------------------------
    def gen_grass_variant(self, r, g, b, dim):
        if dim:
            r = r * 55 // 100
            g = g * 55 // 100
            b = b * 55 // 100
        surf = mk_surf(TILE_SIZE, TILE_SIZE, C(r, g, b))
        dr = r * 88 // 100
        dg = g * 88 // 100
        db = b * 88 // 100
        lr = min(255, r * 115 // 100)
        lg = min(255, g * 115 // 100)
        lb = min(255, b * 115 // 100)
        draw_box(surf, 0, 0, 8, 8, C(dr, dg, db))
        draw_box(surf, 16, 16, 10, 10, C(dr, dg, db))
        draw_box(surf, 24, 4, 6, 6, C(lr, lg, lb))
        return surf

    def gen_blocky_tilled(self):
        surf = mk_surf(TILE_SIZE, TILE_SIZE, C(115, 85, 55))
        draw_box(surf, 0, 4, TILE_SIZE, 4, C(90, 65, 40))
        draw_box(surf, 0, 14, TILE_SIZE, 4, C(90, 65, 40))
        draw_box(surf, 0, 24, TILE_SIZE, 4, C(90, 65, 40))
        return surf

    def gen_blocky_watered(self):
        surf = mk_surf(TILE_SIZE, TILE_SIZE, C(60, 45, 30))
        draw_box(surf, 0, 4, TILE_SIZE, 4, C(45, 75, 130))
        draw_box(surf, 0, 14, TILE_SIZE, 4, C(45, 75, 130))
        draw_box(surf, 0, 24, TILE_SIZE, 4, C(45, 75, 130))
        return surf

    def gen_blocky_house(self):
        surf = mk_surf(TILE_SIZE, TILE_SIZE, C(190, 180, 165))
        draw_box(surf, 0, 0, TILE_SIZE, 4, C(140, 40, 40))
        draw_box(surf, 2, 4, TILE_SIZE - 4, 4, C(165, 50, 50))
        draw_box(surf, 4, 14, 10, 10, C(50, 50, 50))
        draw_box(surf, 5, 15, 8, 8, C(150, 220, 240))
        draw_box(surf, 5, 15, 3, 3, C(255, 255, 255))
        draw_box(surf, 20, 12, 10, 20, C(100, 65, 40))
        return surf

    def gen_blocky_pen(self):
        surf = mk_surf(TILE_SIZE, TILE_SIZE, C(120, 110, 85))
        fc = C(145, 105, 65)
        draw_box(surf, 0, 0, TILE_SIZE, 4, fc)
        draw_box(surf, 0, TILE_SIZE - 4, TILE_SIZE, 4, fc)
        draw_box(surf, 0, 0, 4, TILE_SIZE, fc)
        draw_box(surf, TILE_SIZE - 4, 0, 4, TILE_SIZE, fc)
        return surf

    def gen_blocky_farmer(self):
        surf = mk_surf(20, 26, C(0, 0, 0))
        draw_box(surf, 9, 0, 2, 1, C(240, 210, 30))
        draw_box(surf, 7, 1, 6, 1, C(240, 210, 30))
        draw_box(surf, 5, 2, 10, 1, C(240, 210, 30))
        draw_box(surf, 2, 3, 16, 1, C(245, 220, 40))
        draw_box(surf, 4, 4, 12, 10, C(240, 195, 155))
        draw_box(surf, 5, 7, 3, 2, C(255, 255, 255))
        draw_box(surf, 6, 7, 1, 2, C(30, 80, 190))
        draw_box(surf, 12, 7, 3, 2, C(255, 255, 255))
        draw_box(surf, 12, 7, 1, 2, C(30, 80, 190))
        draw_box(surf, 3, 14, 14, 10, C(45, 100, 185))
        draw_box(surf, 6, 14, 8, 4, C(60, 150, 65))
        draw_box(surf, 3, 24, 5, 2, C(50, 45, 40))
        draw_box(surf, 12, 24, 5, 2, C(50, 45, 40))
        draw_box(surf, 5, 14, 1, 9, C(0, 0, 0))
        draw_box(surf, 14, 14, 1, 9, C(0, 0, 0))
        draw_box(surf, 8, 24, 4, 2, C(0, 0, 0))
        return surf

    def gen_npc_mira(self):
        surf = mk_surf(20, 26, C(0, 0, 0))
        draw_box(surf, 5, 2, 10, 3, C(90, 55, 40))
        draw_box(surf, 4, 4, 12, 10, C(240, 195, 155))
        draw_box(surf, 6, 8, 2, 2, C(255, 255, 255))
        draw_box(surf, 12, 8, 2, 2, C(255, 255, 255))
        draw_box(surf, 3, 14, 14, 12, C(210, 70, 130))
        draw_box(surf, 3, 24, 5, 2, C(230, 200, 210))
        draw_box(surf, 12, 24, 5, 2, C(230, 200, 210))
        return surf

    def gen_npc_tobias(self):
        surf = mk_surf(20, 26, C(0, 0, 0))
        draw_box(surf, 5, 1, 10, 3, C(70, 60, 55))
        draw_box(surf, 4, 4, 12, 10, C(225, 180, 140))
        draw_box(surf, 6, 8, 2, 2, C(255, 255, 255))
        draw_box(surf, 12, 8, 2, 2, C(255, 255, 255))
        draw_box(surf, 3, 14, 14, 10, C(60, 70, 95))
        draw_box(surf, 5, 16, 10, 6, C(200, 190, 175))
        draw_box(surf, 3, 24, 5, 2, C(50, 45, 40))
        draw_box(surf, 12, 24, 5, 2, C(50, 45, 40))
        return surf

    def gen_crop_stage_0(self):
        surf = mk_surf(12, 12, C(0, 0, 0))
        draw_box(surf, 4, 4, 4, 4, C(90, 215, 65))
        return surf

    def gen_turnip_stage_1(self):
        surf = mk_surf(16, 16, C(0, 0, 0))
        draw_box(surf, 4, 2, 8, 4, C(60, 155, 70))
        draw_box(surf, 6, 6, 4, 6, C(140, 65, 160))
        return surf

    def gen_turnip_stage_2(self):
        surf = mk_surf(22, 22, C(0, 0, 0))
        draw_box(surf, 6, 0, 10, 6, C(45, 145, 60))
        draw_box(surf, 2, 6, 18, 10, C(155, 60, 175))
        draw_box(surf, 4, 16, 14, 6, C(245, 240, 250))
        return surf

    def gen_carrot_stage_2(self):
        surf = mk_surf(20, 22, C(0, 0, 0))
        draw_box(surf, 5, 0, 10, 6, C(50, 150, 60))
        draw_box(surf, 4, 6, 12, 14, C(240, 145, 45))
        draw_box(surf, 7, 18, 6, 4, C(255, 195, 110))
        return surf

    def gen_melon_stage_1(self):
        surf = mk_surf(16, 16, C(0, 0, 0))
        draw_box(surf, 2, 4, 12, 8, C(35, 95, 45))
        draw_box(surf, 5, 4, 2, 8, C(75, 155, 80))
        return surf

    def gen_melon_stage_2(self):
        surf = mk_surf(24, 22, C(0, 0, 0))
        draw_box(surf, 0, 0, 24, 22, C(30, 90, 40))
        draw_box(surf, 4, 0, 3, 22, C(80, 165, 85))
        draw_box(surf, 11, 0, 3, 22, C(80, 165, 85))
        draw_box(surf, 18, 0, 3, 22, C(80, 165, 85))
        return surf

    def gen_wheat_stage(self):
        surf = mk_surf(16, 22, C(0, 0, 0))
        draw_box(surf, 7, 4, 2, 18, C(150, 120, 40))
        draw_box(surf, 3, 0, 10, 6, C(230, 195, 70))
        return surf

    def gen_potato_stage(self):
        surf = mk_surf(18, 16, C(0, 0, 0))
        draw_box(surf, 3, 8, 12, 8, C(160, 120, 70))
        draw_box(surf, 5, 0, 8, 8, C(70, 155, 70))
        return surf

    def gen_corn_stage(self):
        surf = mk_surf(14, 24, C(0, 0, 0))
        draw_box(surf, 5, 6, 4, 18, C(70, 140, 55))
        draw_box(surf, 3, 0, 8, 8, C(230, 200, 60))
        return surf

    def gen_voxel_chicken(self):
        surf = mk_surf(18, 18, C(0, 0, 0))
        draw_box(surf, 4, 4, 12, 10, C(245, 245, 245))
        draw_box(surf, 12, 0, 6, 6, C(255, 255, 255))
        draw_box(surf, 14, 4, 4, 3, C(250, 170, 25))
        draw_box(surf, 13, 1, 2, 2, C(10, 10, 10))
        draw_box(surf, 12, 6, 3, 2, C(225, 40, 40))
        return surf

    def gen_voxel_cow(self):
        surf = mk_surf(26, 20, C(0, 0, 0))
        draw_box(surf, 6, 2, 20, 14, C(100, 75, 60))
        draw_box(surf, 10, 2, 6, 6, C(240, 240, 240))
        draw_box(surf, 18, 8, 6, 5, C(240, 240, 240))
        draw_box(surf, 0, 4, 8, 8, C(90, 65, 50))
        draw_box(surf, 0, 8, 4, 4, C(245, 175, 185))
        draw_box(surf, 1, 9, 1, 2, C(40, 35, 35))
        draw_box(surf, 3, 9, 1, 2, C(40, 35, 35))
        draw_box(surf, 4, 5, 2, 2, C(255, 255, 255))
        draw_box(surf, 5, 5, 1, 2, C(10, 10, 10))
        draw_box(surf, 7, 16, 3, 4, C(70, 50, 40))
        draw_box(surf, 11, 16, 3, 4, C(70, 50, 40))
        draw_box(surf, 18, 16, 3, 4, C(70, 50, 40))
        draw_box(surf, 22, 16, 3, 4, C(70, 50, 40))
        return surf

    def gen_voxel_sheep(self):
        surf = mk_surf(22, 18, C(0, 0, 0))
        draw_box(surf, 4, 2, 16, 12, C(250, 250, 245))
        draw_box(surf, 0, 6, 6, 6, C(60, 55, 55))
        draw_box(surf, 1, 8, 1, 2, C(230, 230, 230))
        draw_box(surf, 3, 8, 1, 2, C(230, 230, 230))
        draw_box(surf, 6, 14, 3, 4, C(60, 55, 55))
        draw_box(surf, 14, 14, 3, 4, C(60, 55, 55))
        return surf

    # ------------------------------------------------------------------
    # HELPERS
    # ------------------------------------------------------------------
    def get_time_period(self):
        used = self.max_stamina - self.stamina
        frac = used * 100 // self.max_stamina
        if frac < 25: return "MORNING"
        if frac < 50: return "AFTERNOON"
        if frac < 85: return "EVENING"
        return "NIGHT"

    def get_plus_shape(self, tx, ty):
        coords = [(tx, ty)]
        if tx - 1 >= 0: coords.append((tx - 1, ty))
        if tx + 1 < WORLD_COLS: coords.append((tx + 1, ty))
        if ty - 1 >= 0: coords.append((tx, ty - 1))
        if ty + 1 < WORLD_ROWS: coords.append((tx, ty + 1))
        return coords

    def add_to_bag(self, item, qty):
        if item in self.inventory:
            self.inventory[item] = self.inventory[item] + qty
        else:
            self.inventory[item] = qty

    def bag_count(self, item):
        if item in self.inventory:
            return self.inventory[item]
        return 0

    def bag_summary_text(self):
        parts = []
        shown = 0
        for i in range(len(BAG_DISPLAY_ORDER)):
            item = BAG_DISPLAY_ORDER[i]
            qty = self.bag_count(item)
            if qty > 0:
                parts.append(item + " x" + str(qty))
                shown = shown + 1
        if shown == 0:
            return "BAG: (empty)"
        text = "BAG: "
        for i in range(len(parts)):
            if i > 0: text = text + ", "
            text = text + parts[i]
        return text

    def roll_new_quest(self):
        idx = self._next_rand() % len(QUEST_ITEM_POOL)
        item = QUEST_ITEM_POOL[idx]
        qty = (self._next_rand() % 3) + 1
        reward = (ITEM_VALUES[item] * qty * 3) // 2
        self.npc["order_item"] = item
        self.npc["order_qty"] = qty
        self.npc["reward"] = reward

    # ------------------------------------------------------------------
    # CORE LOGIC
    # ------------------------------------------------------------------
    def calculate_snapped_target(self):
        center_x = self.px + 10
        center_y = self.py + 13 - MAP_Y_OFFSET
        self.target_idx_x = int(center_x / TILE_SIZE)
        self.target_idx_y = int(center_y / TILE_SIZE)

        if self.target_idx_x < 0: self.target_idx_x = 0
        if self.target_idx_x >= WORLD_COLS: self.target_idx_x = WORLD_COLS - 1
        if self.target_idx_y < 0: self.target_idx_y = 0
        if self.target_idx_y >= WORLD_ROWS: self.target_idx_y = WORLD_ROWS - 1

    def execute_action(self):
        tile = self.map[self.target_idx_x][self.target_idx_y]
        tool_name = self.tools[self.current_tool]
        cost = self.tool_costs.get(tool_name, 0)

        if cost > 0 and self.stamina < cost:
            return

        if tool_name == "HOE (TILL)":
            if self.upgrades["hoe"]:
                coords = self.get_plus_shape(self.target_idx_x, self.target_idx_y)
            else:
                coords = [(self.target_idx_x, self.target_idx_y)]
            did_any = False
            for i in range(len(coords)):
                cx, cy = coords[i]
                t = self.map[cx][cy]
                if t.terrain == "grass" and t.structure is None:
                    t.terrain = "tilled"
                    did_any = True
            if did_any:
                self.stamina -= cost
                self.audio.play_sfx("till.wav")

        elif tool_name == "WATERING CAN":
            if self.upgrades["can"]:
                coords = self.get_plus_shape(self.target_idx_x, self.target_idx_y)
            else:
                coords = [(self.target_idx_x, self.target_idx_y)]
            did_any = False
            for i in range(len(coords)):
                cx, cy = coords[i]
                t = self.map[cx][cy]
                if t.terrain == "tilled":
                    t.watered = True
                    did_any = True
            if did_any:
                self.stamina -= cost
                self.audio.play_sfx("water.wav")

        elif tool_name in SEED_TOOL_TO_CROP:
            crop = SEED_TOOL_TO_CROP[tool_name]
            data = CROP_DATA[crop]
            if tile.terrain == "tilled" and tile.crop is None and tile.structure is None:
                if self.season in data["seasons"]:
                    if self.money >= data["cost"]:
                        self.money -= data["cost"]
                        tile.crop = crop
                        tile.crop_age = 0
                        self.stamina -= cost
                        self.audio.play_sfx("plant.wav")

        elif tool_name == "BUILD: PEN ($40)":
            if tile.structure is None and tile.crop is None:
                if self.money >= 40:
                    self.money -= 40
                    tile.structure = "pen"
                    self.stamina -= cost
        elif tool_name == "BUILD: HOUSE ($100)":
            if tile.structure is None and tile.crop is None:
                if self.money >= 100:
                    self.money -= 100
                    tile.structure = "house"
                    self.stamina -= cost
        elif tool_name == "BUY: CHICKEN ($50)":
            if tile.structure == "pen" and len(tile.animals) < 4:
                if self.money >= 50:
                    self.money -= 50
                    num = len(tile.animals)
                    ox = 2 if num % 2 == 0 else 14
                    oy = 2 if num < 2 else 14
                    tile.animals.append({"type": "chicken", "fed": False, "has_product": False, "ox": ox, "oy": oy})
                    self.stamina -= cost
        elif tool_name == "BUY: COW ($150)":
            if tile.structure == "pen" and len(tile.animals) < 4:
                if self.money >= 150:
                    self.money -= 150
                    num = len(tile.animals)
                    ox = 2 if num % 2 == 0 else 14
                    oy = 2 if num < 2 else 14
                    tile.animals.append({"type": "cow", "fed": False, "has_product": False, "ox": ox, "oy": oy})
                    self.stamina -= cost
        elif tool_name == "BUY: SHEEP ($120)":
            if tile.structure == "pen" and len(tile.animals) < 4:
                if self.money >= 120:
                    self.money -= 120
                    num = len(tile.animals)
                    ox = 2 if num % 2 == 0 else 14
                    oy = 2 if num < 2 else 14
                    tile.animals.append({"type": "sheep", "fed": False, "has_product": False, "ox": ox, "oy": oy})
                    self.stamina -= cost
        elif tool_name == "FEED ANIMALS ($5)":
            fed_any = False
            for anim in tile.animals:
                if not anim["fed"] and self.money >= 5:
                    self.money -= 5
                    anim["fed"] = True
                    fed_any = True
            if fed_any:
                self.stamina -= cost

        elif tool_name == "HARVEST PRODUCE":
            if tile.crop is not None:
                data = CROP_DATA[tile.crop]
                if tile.crop_age >= data["mature_age"]:
                    self.add_to_bag(tile.crop, 1)
                    tile.crop = None
                    tile.terrain = "grass"
                    self.stamina -= cost
                    self.audio.play_sfx("harvest.wav")
            else:
                for anim in tile.animals:
                    if anim["has_product"]:
                        if anim["type"] == "chicken":
                            product = "EGG"
                        elif anim["type"] == "cow":
                            product = "MILK"
                        else:
                            product = "WOOL"
                        self.add_to_bag(product, 1)
                        anim["has_product"] = False
                        self.stamina -= cost
                        self.audio.play_sfx("harvest.wav")
                        break

        elif tool_name == "COOK MEAL":
            if tile.structure == "house":
                made = False
                for r in range(len(RECIPES)):
                    recipe = RECIPES[r]
                    have_all = True
                    need = recipe["need"]
                    for ing in need:
                        if self.bag_count(ing) < need[ing]:
                            have_all = False
                    if have_all and not made:
                        for ing in need:
                            self.inventory[ing] = self.inventory[ing] - need[ing]
                        self.add_to_bag(recipe["name"], 1)
                        made = True
                        self.stamina -= cost
                        self.audio.play_sfx("cook.wav")

        elif tool_name == "SELL PRODUCE":
            if tile.structure == "house":
                total = 0
                for i in range(len(BAG_DISPLAY_ORDER)):
                    item = BAG_DISPLAY_ORDER[i]
                    qty = self.bag_count(item)
                    if qty > 0:
                        total = total + (ITEM_VALUES[item] * qty)
                        self.inventory[item] = 0
                self.money += total
                if total > 0:
                    self.audio.play_sfx("sell.wav")

        elif tool_name == "BANK: DEPOSIT $20":
            if tile.structure == "house" and self.money >= 20:
                self.money -= 20
                self.bank += 20
        elif tool_name == "BANK: WITHDRAW $20":
            if tile.structure == "house" and self.bank >= 20:
                self.bank -= 20
                self.money += 20

        elif tool_name == "TALK / DELIVER":
            if self.target_idx_x == self.npc["tx"] and self.target_idx_y == self.npc["ty"]:
                item = self.npc["order_item"]
                qty = self.npc["order_qty"]
                if self.bag_count(item) >= qty:
                    self.inventory[item] = self.inventory[item] - qty
                    self.money += self.npc["reward"]
                    self.roll_new_quest()

        elif tool_name == "SHOP: HOE UPGRADE ($150)":
            if self.target_idx_x == self.shopkeeper["tx"] and self.target_idx_y == self.shopkeeper["ty"]:
                if not self.upgrades["hoe"] and self.money >= 150:
                    self.money -= 150
                    self.upgrades["hoe"] = True
        elif tool_name == "SHOP: CAN UPGRADE ($150)":
            if self.target_idx_x == self.shopkeeper["tx"] and self.target_idx_y == self.shopkeeper["ty"]:
                if not self.upgrades["can"] and self.money >= 150:
                    self.money -= 150
                    self.upgrades["can"] = True
        elif tool_name == "SHOP: BACKPACK ($200)":
            if self.target_idx_x == self.shopkeeper["tx"] and self.target_idx_y == self.shopkeeper["ty"]:
                if not self.upgrades["backpack"] and self.money >= 200:
                    self.money -= 200
                    self.upgrades["backpack"] = True
                    self.max_stamina += 20
                    self.stamina += 20

        if self.stamina < 0:
            self.stamina = 0
        if self.stamina > self.max_stamina:
            self.stamina = self.max_stamina

    def advance_day(self):
        if self.map[self.target_idx_x][self.target_idx_y].structure != "house":
            return
        self.audio.play_sfx("sleep.wav")
        self.day += 1
        self.stamina = self.max_stamina

        season_index = ((self.day - 1) // 7) % len(SEASONS)
        self.season = SEASONS[season_index]

        if self._next_rand() % 4 == 0:
            self.weather = "RAINY"
        else:
            self.weather = "SUNNY"

        if self.bank > 0:
            self.bank += self.bank // 50

        for x in range(WORLD_COLS):
            for y in range(WORLD_ROWS):
                tile = self.map[x][y]
                if tile.crop is not None and tile.watered: tile.crop_age += 1
                tile.watered = False
                if self.weather == "RAINY" and tile.crop is not None:
                    tile.watered = True
                for anim in tile.animals:
                    if anim["fed"]: anim["has_product"] = True
                    anim["fed"] = False

    def update(self, pad, edges):
        if pad.left:  self.px = self.px - self.walk_speed
        if pad.right: self.px = self.px + self.walk_speed
        if pad.up:    self.py = self.py - self.walk_speed
        if pad.down:  self.py = self.py + self.walk_speed

        if self.px < 0: self.px = 0
        if self.px > (WORLD_COLS * TILE_SIZE) - 20: self.px = float((WORLD_COLS * TILE_SIZE) - 20)
        if self.py < MAP_Y_OFFSET: self.py = float(MAP_Y_OFFSET)
        if self.py > (WORLD_ROWS * TILE_SIZE) + MAP_Y_OFFSET - 26: self.py = float(
            (WORLD_ROWS * TILE_SIZE) + MAP_Y_OFFSET - 26)

        self.camera_x = int(round(self.px - (W / 2.0)))
        self.camera_y = int(round(self.py - (H / 2.0)))

        if self.camera_x < 0: self.camera_x = 0
        if self.camera_x > (WORLD_COLS * TILE_SIZE) - W: self.camera_x = (WORLD_COLS * TILE_SIZE) - W
        if self.camera_y < 0: self.camera_y = 0
        if self.camera_y > ((WORLD_ROWS * TILE_SIZE) + MAP_Y_OFFSET) - H: self.camera_y = ((
                                                                                                       WORLD_ROWS * TILE_SIZE) + MAP_Y_OFFSET) - H

        self.calculate_snapped_target()

        if edges.circle:
            self.current_tool = (self.current_tool + 1) % len(self.tools)
            self.audio.play_sfx("click.wav")
        elif edges.cross:
            self.execute_action()
        elif edges.start:
            self.advance_day()

    def draw(self, screen):
        canvas = mk_surf(W, H, C(15, 20, 18))
        draw_box(canvas, 0, 0, W, MAP_Y_OFFSET - 3, C(40, 40, 45))

        time_period = self.get_time_period()

        if self.font:
            self.font.drawText(canvas, 12, 4,
                                "DAY " + str(self.day) + "  " + self.season + "  " + self.weather)
            self.font.drawText(canvas, 12, 18,
                                "CASH: $" + str(self.money) + "   BANK: $" + str(self.bank))
            self.font.drawText(canvas, 12, 32,
                                "ENERGY: " + str(self.stamina) + "/" + str(self.max_stamina) + "  " + time_period)
            self.font.drawText(canvas, 12, 46,
                                "TOOL (O): " + self.tools[self.current_tool])
            self.font.drawText(canvas, 12, 60, self.bag_summary_text())

            target_tile = self.map[self.target_idx_x][self.target_idx_y]
            if target_tile.structure == "house":
                self.font.drawText(canvas, 100, 254, "[HOUSE - PRESS START TO SLEEP]")
            elif self.target_idx_x == self.npc["tx"] and self.target_idx_y == self.npc["ty"]:
                if time_period == "NIGHT":
                    self.font.drawText(canvas, 60, 254, "[MIRA IS ASLEEP - COME BACK IN THE MORNING]")
                else:
                    self.font.drawText(canvas, 40, 254,
                                        "MIRA WANTS " + str(self.npc["order_qty"]) + "x " + self.npc["order_item"] +
                                        " (PAYS $" + str(self.npc["reward"]) + ")")
            elif self.target_idx_x == self.shopkeeper["tx"] and self.target_idx_y == self.shopkeeper["ty"]:
                if time_period == "NIGHT":
                    self.font.drawText(canvas, 60, 254, "[TOBIAS IS ASLEEP - COME BACK IN THE MORNING]")
                else:
                    self.font.drawText(canvas, 60, 254, "[TOBIAS - TOOL UPGRADES AVAILABLE]")

        is_night = (time_period == "NIGHT")
        grass_tex = self.tex_grass_night[self.season] if is_night else self.tex_grass_day[self.season]

        # --- FRUSTUM CULLING OPTIMIZATION LOOP ---
        start_x = max(0, self.camera_x // TILE_SIZE)
        end_x = min(WORLD_COLS, (self.camera_x + W) // TILE_SIZE + 2)
        start_y = max(0, (self.camera_y - MAP_Y_OFFSET) // TILE_SIZE)
        end_y = min(WORLD_ROWS, (self.camera_y - MAP_Y_OFFSET + H) // TILE_SIZE + 2)

        for x in range(start_x, end_x):
            for y in range(start_y, end_y):
                rx = (x * TILE_SIZE) - self.camera_x
                ry = (MAP_Y_OFFSET + (y * TILE_SIZE)) - self.camera_y
                tile = self.map[x][y]

                if tile.watered:
                    canvas.blit(self.tex_watered, 0, 0, TILE_SIZE, TILE_SIZE, rx, ry, False)
                elif tile.terrain == "tilled":
                    canvas.blit(self.tex_tilled, 0, 0, TILE_SIZE, TILE_SIZE, rx, ry, False)
                else:
                    canvas.blit(grass_tex, 0, 0, TILE_SIZE, TILE_SIZE, rx, ry, False)

                if tile.structure == "house":
                    canvas.blit(self.art_house, 0, 0, TILE_SIZE, TILE_SIZE, rx, ry, False)
                elif tile.structure == "pen":
                    canvas.blit(self.art_pen, 0, 0, TILE_SIZE, TILE_SIZE, rx, ry, False)

                if x == self.npc["tx"] and y == self.npc["ty"]:
                    canvas.blit(self.art_mira, 0, 0, 20, 26, rx, ry, True)
                elif x == self.shopkeeper["tx"] and y == self.shopkeeper["ty"]:
                    canvas.blit(self.art_tobias, 0, 0, 20, 26, rx, ry, True)

                if tile.crop is not None:
                    data = CROP_DATA[tile.crop]
                    if tile.crop_age == 0:
                        canvas.blit(self.art_sprout, 0, 0, 12, 12, rx + 10, ry + 12, True)
                    elif tile.crop == "TURNIP":
                        if tile.crop_age < data["mature_age"]:
                            canvas.blit(self.art_turnip_med, 0, 0, 16, 16, rx + 8, ry + 10, True)
                        else:
                            canvas.blit(self.art_turnip_mat, 0, 0, 22, 22, rx + 5, ry + 6, True)
                    elif tile.crop == "CARROT":
                        canvas.blit(self.art_carrot_mat, 0, 0, 20, 22, rx + 6, ry + 6, True)
                    elif tile.crop == "MELON":
                        if tile.crop_age < data["mature_age"]:
                            canvas.blit(self.art_melon_med, 0, 0, 16, 16, rx + 8, ry + 10, True)
                        else:
                            canvas.blit(self.art_melon_mat, 0, 0, 24, 22, rx + 4, ry + 5, True)
                    elif tile.crop == "WHEAT":
                        canvas.blit(self.art_wheat_mat, 0, 0, 16, 22, rx + 8, ry + 8, True)
                    elif tile.crop == "POTATO":
                        canvas.blit(self.art_potato_mat, 0, 0, 18, 16, rx + 7, ry + 12, True)
                    elif tile.crop == "CORN":
                        canvas.blit(self.art_corn_mat, 0, 0, 14, 24, rx + 9, ry + 6, True)

                for anim in tile.animals:
                    if anim["type"] == "chicken":
                        art = self.art_chicken
                    elif anim["type"] == "cow":
                        art = self.art_cow
                    else:
                        art = self.art_sheep
                    canvas.blit(art, 0, 0, art.width, art.height, rx + anim["ox"], ry + anim["oy"], True)
                    if anim["has_product"] and self.font:
                        self.font.drawText(canvas, rx + anim["ox"] + 12, ry + anim["oy"] - 2, "!")

        # WIREFRAME RETICLE
        reticle = mk_surf(TILE_SIZE, TILE_SIZE, C(0, 0, 0))
        draw_box(reticle, 0, 0, TILE_SIZE, 1, C(255, 255, 255))
        draw_box(reticle, 0, TILE_SIZE - 1, TILE_SIZE, 1, C(255, 255, 255))
        draw_box(reticle, 0, 0, 1, TILE_SIZE, C(255, 255, 255))
        draw_box(reticle, TILE_SIZE - 1, 0, 1, TILE_SIZE, C(255, 255, 255))

        reticle_rx = (self.target_idx_x * TILE_SIZE) - self.camera_x
        reticle_ry = (MAP_Y_OFFSET + (self.target_idx_y * TILE_SIZE)) - self.camera_y
        canvas.blit(reticle, 0, 0, TILE_SIZE, TILE_SIZE, reticle_rx, reticle_ry, True)

        canvas.blit(self.art_player, 0, 0, 20, 26,
                    int(round(self.px - self.camera_x)), int(round(self.py - self.camera_y)), True)

        screen.blit(canvas, 0, 0, W, H, 0, 0, False)


class ActionEdgeDetector:
    def __init__(self):
        self.old_pad = {}
        self.circle = self.cross = self.start = False

    def update(self, pad):
        def edge(name, current_val):
            return current_val and not self.old_pad.get(name, False)

        self.circle = edge('o', pad.circle)
        self.cross = edge('x', pad.cross)
        self.start = edge('s', pad.start)
        self.old_pad = {'o': pad.circle, 'x': pad.cross, 's': pad.start}


def main():
    try:
        screen = psp2d.Screen()
        edges = ActionEdgeDetector()
        game = HarvestCraftFluid()
        while True:
            pad = psp2d.Controller()
            edges.update(pad)
            game.update(pad, edges)
            game.draw(screen)
            screen.swap()

    except Exception, e:
        log = open("ms0:/voxel_graphics_crash.txt", "w")
        log.write(str(e))
        log.close()


if __name__ == "__main__": main()
