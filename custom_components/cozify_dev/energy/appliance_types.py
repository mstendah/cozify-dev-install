"""The fixed list of common household appliance types and how they map to the catalogue kinds. Pure data, no
Home Assistant imports, so that the tools in tools/ read the same list."""
from __future__ import annotations

# What kind of appliance it is: the most common household appliances (type -> the group that decides the icon).
TYPES = {
    "washing_machine": "laundry", "tumble_dryer": "laundry", "dishwasher": "kitchen", "oven": "kitchen",
    "hob": "kitchen", "microwave_oven": "kitchen", "refrigerator": "cooling", "freezer": "cooling",
    "coffee_machine": "kitchen", "kettle": "kitchen", "toaster": "kitchen", "sauna_heater": "sauna",
    "ev_charger": "ev", "air_heat_pump": "heating", "water_heater": "water", "floor_heating": "heating",
    "electric_heater": "heating", "tv": "other", "computer": "other", "vacuum_cleaner": "other", "other": "other",
}
TYPE_KEYS = list(TYPES)
TYPE_KEY_SET = frozenset(TYPES)
KIND_TYPE = {       # the catalogue's kind -> type
    "sauna": "sauna_heater", "ev": "ev_charger", "air_heat_pump": "air_heat_pump", "coffee_machine": "coffee_machine",
    "dishwasher": "dishwasher", "dryer": "tumble_dryer", "fridge": "refrigerator", "freezer": "freezer",
    "hob": "hob", "microwave": "microwave_oven", "oven": "oven", "washer": "washing_machine",
    "water_heater": "water_heater", "floor_heating": "floor_heating",
}
TYPE_KIND = {t: k for k, t in KIND_TYPE.items()}


# How a sensor placed in or next to an appliance shows when it runs (data, not code: new kinds are added here, for every home).
# "cooling": the temperature falls while it runs (fridge, freezer, wine cooler); "heating": it rises (heaters, ovens, sauna,
# heat pumps, water heaters); "power": a plug or charger that measures the appliance itself (on while it draws power).
# lag_s: how long after the power a temperature answers. Keys are types of TYPES, or the catalogue kinds of compressors.py.
SENSOR_RULES = {
    "refrigerator": {"direction": "cooling", "lag_s": 300}, "freezer": {"direction": "cooling", "lag_s": 300},
    "wine_cooler": {"direction": "cooling", "lag_s": 300}, "fridge": {"direction": "cooling", "lag_s": 300},
    "sauna_heater": {"direction": "heating", "lag_s": 600}, "oven": {"direction": "heating", "lag_s": 300},
    "electric_heater": {"direction": "heating", "lag_s": 600}, "floor_heating": {"direction": "heating", "lag_s": 1200},
    "air_heat_pump": {"direction": "heating", "lag_s": 600}, "water_heater": {"direction": "heating", "lag_s": 600},
    "hob": {"direction": "heating", "lag_s": 120}, "coffee_machine": {"direction": "heating", "lag_s": 120},
    "kettle": {"direction": "heating", "lag_s": 60},
}
