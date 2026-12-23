from enum import Enum


class DietType(str, Enum):
    VEG = "veg"
    JAIN = "jain"
    EGGETARIAN = "eggetarian"
    NONVEG = "nonveg"
