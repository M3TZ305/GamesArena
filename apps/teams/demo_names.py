"""Stable names shared by new fixtures and the opt-in demo refresh."""
import random

NAMES = (
    "Rakan Omar Faisal Badr Saad Yara Layan Rayan Majed Sami Talal Ziyad "
    "Noura Fahad Sara Nawaf Dana Salman Khalid Hala Sultan Reem Hamad Ali "
    "Nasser Ahmad Walid Lama Tariq Faris Hessa Abdullah Mishal Saud "
    "Maha Dalia Azzam Zayd Tamim Anas Raghad Manal Hassan Yazeed Abeer "
    "Hanan Amani Marwan Mona Fawaz Ibrahim Hamza Youssef Rana Haya Yasser "
    "Basel Laila Abdulaziz Bandar Khalil Joud Anoud Saleh Majd Aseel Jaber Adel"
).split()

CLUBS = [
    "Vortex Five", "Raven Guard", "Mirage Core", "Strike Force",
    "Sandstorm Crew", "Frost Front", "Skyfall Squad", "Havoc Elite",
    "Eclipse Union", "Volt Surge", "Team Titans", "Pulse Collective",
    "Turbo League", "Drift United", "Apex Drivers", "Nitro Club",
    "Dynasty Five", "Phantom Order", "Reign Esports", "Oracle Guild",
    "Shadow Unit", "Venom Strike", "Blackout Five", "Recoil Crew",
    "Majd FC", "Zenith United", "Rimal FC", "Qimma Athletic",
    "Ronin Dojo", "Fury Fighters", "Knockout Rivals", "Blaze Combat",
]


def identity(index):
    name = NAMES[index % len(NAMES)]
    rng = random.Random(3107 + index)
    letter = rng.choice("abcdefghjkmnqrstvwxyz")
    # Each repeat of a first name uses a different format.
    formats = [name + letter.upper(), letter.upper() + "-" + name, name + "-" + letter.upper(),
               name + "_" + letter.upper()]
    offset = random.Random(name).randrange(len(formats))
    return name, formats[(index // len(NAMES) + offset) % len(formats)]
