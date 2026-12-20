"""Arena display labels for the canonical weapon category keys."""

WEAPON_GROUP_LABELS = {
    "Axes": "Axe",
    "Bows": "Bow",
    "Catapults": "Catapult",
    "Clubs": "Club",
    "Entanglers": "Entangler",
    "Flails": "Flail",
    "Hammers": "Hammer",
    "Hand Weapons": "Hand weapon",
    "Lances": "Lance",
    "Rams": "Ram",
    "Scythes": "Scythe",
    "Shields": "Shield",
    "Slings": "Sling",
    "Spears": "Spear",
    "Special": "Special",
    "Staves": "Staff",
    "Swords": "Sword",
    "Thrown": "Thrown",
    "Unarmed": "Unarmed",
}


def weapon_group_display_label(group):
    """Return presentation wording without changing the canonical group key."""
    return WEAPON_GROUP_LABELS.get(group, group)
