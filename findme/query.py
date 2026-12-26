"""Expansion locale de requêtes FR → EN (aucun service externe, aucune clé API).

SigLIP 2 comprend le français, mais mêler une variante anglaise à la requête
améliore les concepts dont les légendes d'images sont majoritairement anglaises.
Le lexique est volontairement petit, générique et lisible : pas de règle par
requête de benchmark.
"""
from __future__ import annotations

import re
import unicodedata

import numpy as np

from .config import QUERY_EXPANSION_WEIGHT

# Expressions multi-mots d'abord (remplacement par motif le plus long).
_PHRASES = {
    "feu de camp": "campfire",
    "feu de bois": "wood fire",
    "pont de bois": "wooden bridge",
    "passage a niveau": "level crossing",
    "terrain de jeu": "playground",
    "aire de jeux": "playground",
    "etoile de mer": "starfish",
    "marché de noel": "christmas market",
    "marche de noel": "christmas market",
    "chat tigre": "tabby cat",
    "pull en laine": "wool sweater",
    "a motifs": "patterned",
    "vue du ciel": "aerial view",
    "vue du bas": "view from below",
    "carte postale": "postcard",
    "route de montagne": "mountain road",
    "coucher du soleil": "sunset",
    "lever du soleil": "sunrise",
    "groupe de jazz": "jazz band",
    "coureurs cyclistes": "cyclists",
    "costume traditionnel": "traditional costume",
    "en rouge": "in red",
    "dans la cuisine": "in the kitchen",
    "moyen de transport": "transport",
    "arret de bus": "bus stop",
    "arret de tram": "tram stop",
    "feu rouge": "red traffic light",
    "feu vert": "green traffic light",
    "feu de circulation": "traffic light",
    "passage pieton": "pedestrian crossing",
    "passage clouté": "pedestrian crossing",
    "salle de concert": "concert hall",
    "salle de musée": "museum gallery",
    "voie ferree": "railway track",
    "gare routiere": "bus station",
    "gare ferroviaire": "train station",
    "quai de gare": "train platform",
    "bord de mer": "seaside",
    "bord de plage": "beach",
    "chateau d'eau": "water tower",
    "salle de classe": "classroom",
    "station de metro": "subway station",
    "machine a cafe": "coffee machine",
    "marché aux fleurs": "flower market",
    "marche aux fleurs": "flower market",
    "marché de rue": "street market",
    "marche de rue": "street market",
    "chien de prairie": "dog",
    "petit chien": "small dog",
    "gros chien": "big dog",
    "jeune femme": "young woman",
    "jeune homme": "young man",
    "personne agée": "elderly person",
    "personne agee": "elderly person",
    "gros plan": "close-up",
    "plein air": "outdoors",
    "en plein air": "outdoors",
    "la nuit": "at night",
    "le jour": "daytime",
    "en hiver": "winter",
    "en été": "summer",
    "en ete": "summer",
}

_WORDS = {
    # véhicules / transports
    "tram": "tram", "tramway": "tram", "streetcar": "tram",
    "bus": "bus", "autobus": "bus", "navette": "shuttle bus",
    "train": "train", "rail": "rail", "locomotive": "locomotive",
    "metro": "subway", "métro": "subway",
    "voiture": "car", "automobile": "car", "auto": "car", "vehicule": "vehicle",
    "véhicule": "vehicle", "camion": "truck", "camionnette": "van",
    "moto": "motorcycle", "scooter": "scooter", "velo": "bicycle", "vélo": "bicycle",
    "bicyclette": "bicycle", "cycliste": "cyclist", "trottinette": "scooter",
    "ambulance": "ambulance", "taxi": "taxi", "avion": "airplane", "bateau": "boat",
    "navire": "ship", "ferry": "ferry", "pompiers": "fire engine",
    "police": "police", "circulation": "traffic", "embouteillage": "traffic jam",
    "route": "road", "autoroute": "highway", "rue": "street", "avenue": "avenue",
    "ruelle": "alley", "chemin": "path", "trottoir": "sidewalk", "pont": "bridge",
    "tunnel": "tunnel", "carrefour": "intersection", "place": "square",
    "parking": "parking lot", "gare": "train station", "station": "station",
    "quai": "platform", "arret": "stop", "arrêt": "stop", "feu": "traffic light",
    "rail": "rail", "rails": "rails", "wagon": "train car", "voie": "track",
    "piste": "track", "billet": "ticket", "valise": "suitcase",
    # personnes / ville
    "personne": "person", "personnes": "people", "gens": "people", "foule": "crowd",
    "homme": "man", "femme": "woman", "enfant": "child", "enfants": "children",
    "bebe": "baby", "bébé": "baby", "fille": "girl", "garcon": "boy", "garçon": "boy",
    "passant": "pedestrian", "passants": "pedestrians", "piéton": "pedestrian",
    "pieton": "pedestrian", "conducteur": "driver", "chauffeur": "driver",
    "vendeur": "vendor", "marchand": "vendor", "client": "customer",
    "musicien": "musician", "danseur": "dancer", "danseuse": "dancer",
    "joueur": "player", "cuisinier": "cook", "serveur": "waiter",
    "ville": "city", "village": "village", "quartier": "neighborhood",
    "batiment": "building", "bâtiment": "building", "immeuble": "building",
    "maison": "house", "magasin": "shop", "boutique": "shop", "marche": "market",
    "marché": "market", "etal": "stall", "étal": "stall", "stand": "stall",
    "restaurant": "restaurant", "cafe": "cafe", "café": "cafe", "terrasse": "terrace",
    "musee": "museum", "musée": "museum", "eglise": "church", "église": "church",
    "chateau": "castle", "monument": "monument", "fontaine": "fountain",
    "parc": "park", "jardin": "garden", "arbre": "tree", "arbres": "trees",
    "fleur": "flower", "fleurs": "flowers", "plante": "plant", "herbe": "grass",
    "montagne": "mountain", "colline": "hill", "riviere": "river",
    "vallée": "valley", "vallee": "valley", "lac": "lake", "mer": "sea",
    "ocean": "ocean", "océan": "ocean", "plage": "beach", "sable": "sand",
    "vague": "wave", "vagues": "waves", "rocher": "rock", "rochers": "rocks",
    "foret": "forest", "forêt": "forest", "bois": "woods", "champ": "field",
    "campagne": "countryside", "ciel": "sky", "nuage": "cloud", "nuages": "clouds",
    "soleil": "sun", "coucher": "sunset", "lever": "sunrise", "coucher de soleil": "sunset",
    "neige": "snow", "neigeux": "snowy", "pluie": "rain", "pluvieux": "rainy",
    "orage": "storm", "tempete": "storm", "tempête": "storm", "brouillard": "fog",
    "glace": "ice", "givre": "frost", "flaque": "puddle", "inondation": "flood",
    # animaux
    "chien": "dog", "chiens": "dogs", "chiot": "puppy", "chat": "cat",
    "chats": "cats", "chatons": "kittens", "cheval": "horse", "chevaux": "horses",
    "poulain": "foal", "jument": "mare", "vache": "cow", "mouton": "sheep",
    "oiseau": "bird", "oiseaux": "birds", "canard": "duck", "poule": "chicken",
    "renard": "fox", "loup": "wolf", "ours": "bear", "tortue": "turtle",
    "papillon": "butterfly", "poisson": "fish", "insecte": "insect",
    # objets / vêtements
    "robe": "dress", "manteau": "coat", "veste": "jacket", "pull": "sweater",
    "chemise": "shirt", "pantalon": "trousers", "short": "shorts", "jupe": "skirt",
    "chapeau": "hat", "casquette": "cap", "lunettes": "glasses", "sac": "bag",
    "sac a dos": "backpack", "parapluie": "umbrella", "ballon": "ball",
    "velo": "bicycle", "vélo": "bicycle", "camion": "truck", "panneau": "sign",
    "horloge": "clock", "lampe": "lamp", "banc": "bench", "chaise": "chair",
    "table": "table", "tasse": "cup", "bouteille": "bottle", "verre": "glass",
    "assiette": "plate", "casserole": "pot", "poele": "pan", "couteau": "knife",
    "livre": "book", "telephone": "phone", "téléphone": "phone", "ordinateur": "computer",
    "camera": "camera", "caméra": "camera", "photo": "photo", "affiche": "poster",
    "drapeau": "flag", "cadeau": "gift", "malle": "trunk", "brouette": "wheelbarrow",
    # nourriture
    "nourriture": "food", "repas": "meal", "plat": "dish", "cuisine": "cooking",
    "manger": "eating", "boire": "drinking", "boisson": "drink", "pain": "bread",
    "fromage": "cheese", "viande": "meat", "poisson": "fish", "legume": "vegetable",
    "légume": "vegetable", "legumes": "vegetables", "fruit": "fruit", "fruits": "fruit",
    "pomme": "apple", "banane": "banana", "orange": "orange", "citron": "lemon",
    "tomate": "tomato", "salade": "salad", "soupe": "soup", "pates": "pasta",
    "pâtes": "pasta", "riz": "rice", "oeuf": "egg", "œuf": "egg", "oeufs": "eggs",
    "gâteau": "cake", "gateau": "cake", "glace": "ice cream", "cafe": "coffee",
    "café": "coffee", "thé": "tea", "lait": "milk", "eau": "water",
    "jus": "juice", "biere": "beer", "bière": "beer", "vin": "wine",
    "cuisiner": "cooking", "couper": "cutting", "melanger": "mixing",
    # actions / événements
    "marcher": "walking", "marche": "walking", "courir": "running", "course": "running",
    "sauter": "jumping", "danser": "dancing", "danse": "dance", "chanter": "singing",
    "jouer": "playing", "jeu": "game", "nager": "swimming", "plonger": "diving",
    "grimper": "climbing", "escalader": "climbing", "conduire": "driving",
    "rouler": "riding", "pedaler": "cycling", "pédaler": "cycling",
    "traverser": "crossing", "attendre": "waiting", "regarder": "watching",
    "parler": "talking", "rire": "laughing", "dormir": "sleeping",
    "manger": "eating", "servir": "serving", "acheter": "buying", "vendre": "selling",
    "porter": "carrying", "tirer": "pulling", "pousser": "pushing",
    "voler": "flying", "flotter": "floating", "tomber": "falling",
    "concert": "concert", "scene": "stage", "scène": "stage", "spectacle": "show",
    "parade": "parade", "defile": "parade", "défilé": "parade", "carneval": "carnival",
    "carnaval": "carnival", "fete": "festival", "fête": "festival", "festival": "festival",
    "mariage": "wedding", "sport": "sport", "football": "soccer", "foot": "soccer",
    "basket": "basketball", "tennis": "tennis", "cyclisme": "cycling",
    "manifestation": "demonstration", "cortege": "procession", "cortège": "procession",
    # couleurs / attributs
    "rouge": "red", "bleu": "blue", "bleue": "blue", "vert": "green", "verte": "green",
    "jaune": "yellow", "noir": "black", "noire": "black", "blanc": "white",
    "blanche": "white", "gris": "grey", "grise": "grey", "orange": "orange",
    "rose": "pink", "violet": "purple", "violette": "purple", "marron": "brown",
    "brun": "brown", "brune": "brown", "dore": "golden", "doré": "golden",
    "argente": "silver", "argenté": "silver", "grand": "large", "grande": "large",
    "petit": "small", "petite": "small", "gros": "big", "grosse": "big",
    "vieux": "old", "vieille": "old", "jeune": "young", "neuf": "new",
    "neuve": "new", "long": "long", "longue": "long", "haut": "tall",
    "haute": "tall", "large": "wide", "etroite": "narrow", "étroite": "narrow",
    "beau": "beautiful", "belle": "beautiful", "joli": "pretty", "jolie": "pretty",
    "sombre": "dark", "clair": "light", "claire": "light", "brillant": "bright",
    "lumiere": "light", "lumière": "light", "nuit": "night", "soir": "evening",
    "jour": "day", "matin": "morning", "hiver": "winter", "ete": "summer",
    "été": "summer", "automne": "autumn", "printemps": "spring",
    "plein": "full", "vide": "empty", "ouvert": "open", "ferme": "closed",
    "fermé": "closed", "seul": "alone", "ensemble": "together", "dehors": "outside",
    "dedans": "inside", "interieur": "interior", "intérieur": "interior",
    "exterieur": "exterior", "extérieur": "exterior", "moderne": "modern",
    "ancien": "old", "ancienne": "old", "en mouvement": "moving",
    "en marche": "running", "immobile": "stationary", "assise": "sitting",
    "assis": "sitting", "debout": "standing", "allonge": "lying", "allongé": "lying",
    "avec": "with", "sans": "without", "sur": "on", "dans": "in", "sous": "under",
    "devant": "in front of", "derriere": "behind", "derrière": "behind",
    "pres": "near", "près": "near", "loin": "far", "entre": "between",
    "beaucoup": "many", "quelques": "some", "plusieurs": "several",
    "un": "", "une": "", "des": "", "le": "", "la": "", "les": "", "de": "",
    "du": "", "au": "", "aux": "", "et": "and", "ou": "or", "avec": "with",
    "qui": "", "que": "", "se": "", "sont": "", "est": "",
    "en": "in", "par": "by", "pour": "for", "à": "at", "avec": "with",
    "chiens": "dogs", "chats": "cats", "chevaux": "horses", "oiseaux": "birds",
    "voitures": "cars", "voitures": "cars", "bus": "bus", "trams": "trams",
    "femmes": "women", "hommes": "men", "filles": "girls", "garçons": "boys",
    "garcons": "boys", "enfants": "children", "personnes": "people",
    "robes": "dresses", "manteaux": "coats", "chapeaux": "hats", "sacs": "bags",
    "rues": "streets", "routes": "roads", "ponts": "bridges", "maisons": "houses",
    "batiments": "buildings", "bâtiments": "buildings", "arbres": "trees",
    "fleurs": "flowers", "nuages": "clouds", "vagues": "waves", "rochers": "rocks",
    "montagnes": "mountains", "rivières": "rivers", "rivieres": "rivers",
    "trains": "trains", "avions": "airplanes", "bateaux": "boats", "velos": "bicycles",
    "vélos": "bicycles", "camions": "trucks", "motos": "motorcycles",
    "marchés": "markets", "marches": "markets", "fêtes": "festivals", "fetes": "festivals",
    "danseurs": "dancers", "danseuses": "dancers", "musiciens": "musicians",
    "enfants": "children", "chiots": "puppies", "chatons": "kittens",
    "court": "running", "courent": "running", "marchent": "walking",
    "traverse": "crossing", "traversent": "crossing", "traversant": "crossing",
    "joue": "playing", "jouent": "playing", "mange": "eating", "mangent": "eating",
    "boit": "drinking", "boivent": "drinking", "conduit": "driving",
    "dansent": "dancing", "chante": "singing", "chantent": "singing",
    "nage": "swimming", "nagent": "swimming", "cuisine": "cooking",
    "cuisinent": "cooking", "regarde": "watching", "regardent": "watching",
    "parle": "talking", "parlent": "talking", "rit": "laughing", "rient": "laughing",
    "sauts": "jumping", "saute": "jumping", "sautent": "jumping",
    "stationne": "parked", "parking": "parking", "gare": "station",
    "clair": "light", "claire": "light", "lumineux": "bright", "lumineuse": "bright",
    "grande": "large", "petite": "small", "grosse": "big", "vieille": "old",
    "belles": "beautiful", "beaux": "beautiful", "jolies": "pretty", "jolis": "pretty",
    "sombres": "dark", "clairs": "light", "claires": "light",
    # vocabulaire complémentaire (termes fréquents dans les archives)
    "levrier": "greyhound", "plancher": "floor", "coffre": "chest",
    "sculpte": "carved", "sculptee": "carved", "expose": "displayed",
    "exposee": "displayed", "pierre": "stone", "grave": "engraved",
    "gravee": "engraved", "inscription": "inscriptions",
    "laine": "wool", "motif": "pattern", "noel": "christmas",
    "tigre": "tabby", "tigree": "tabby", "dessous": "underneath",
    "telephone": "phone", "colore": "colorful", "coloree": "colorful",
    "etoile": "star", "bambou": "bamboo", "bambous": "bamboo",
    "vue": "view", "bas": "bottom", "haut": "top", "vetement": "clothes",
    "vetements": "clothes", "averse": "rain shower", "bondé": "crowded",
    "bonde": "crowded", "marmite": "cauldron", "traditionnel": "traditional",
    "traditionnelle": "traditional", "galop": "galloping", "pre": "meadow",
    "joue": "toy", "jouets": "toys", "groupe": "band", "batteur": "drummer",
    "saxophone": "saxophone", "saxophones": "saxophones",
    "coureur": "rider", "coureurs": "riders", "cycliste": "cyclist",
    "cyclistes": "cyclists", "promene": "walking", "promener": "walking",
    "laisse": "leash", "passe": "passing", "passer": "passing",
    "dessus": "above", "barque": "boat", "bateau": "boat",
    "passager": "passenger", "passagers": "passengers", "cloture": "fence",
    "assises": "sitting", "assise": "sitting", "terrasse": "terrace",
    "parasol": "umbrella", "parasols": "umbrellas", "silhouette": "silhouette",
    "vol": "flight", "meme": "same", "leger": "light", "legere": "light",
    "circulant": "moving", "viaduc": "viaduct", "grille": "fence",
    "attaches": "attached", "attache": "attached", "defile": "parade",
    "historique": "historic", "historiques": "historic",
    "spectateur": "spectator", "spectateurs": "spectators",
    "niveau": "level", "anime": "lively", "animee": "lively",
    "adulte": "adult", "adultes": "adults", "lit": "bed",
    "posant": "posing", "pose": "posing", "forêt": "forest",
    "interieur": "interior", "exterieur": "exterior", "gare": "station",
    "marchandise": "goods", "camionnette": "van", "tramway": "tram",
    "velo": "bicycle", "vélos": "bicycles", "cyclabilite": "cycling",
    "brouette": "wheelbarrow", "escabeau": "step ladder",
    "parapluie": "umbrella", "parapluies": "umbrellas", "sac": "bag",
    "cagette": "crate", "panier": "basket", "cabas": "basket",
    "fleuriste": "florist", "primeur": "greengrocer", "boulangerie": "bakery",
    "boulanger": "baker", "patisserie": "pastry shop", "vitrine": "window",
    "devanture": "storefront", "enseigne": "sign", "banderole": "banner",
    "affiche": "poster", "graffiti": "graffiti", "fresque": "mural",
    "fontaine": "fountain", "kiosque": "kiosk", "abribus": "bus shelter",
    "toboggan": "slide", "balancoire": "swing", "bascule": "seesaw",
    "tourniquet": "roundabout", "bac": "sandbox", "escalade": "climbing",
    "ruelle": "alley", "trottoir": "sidewalk", "chaussee": "roadway",
    "rue": "street", "avenue": "avenue", "boulevard": "boulevard",
    "passage": "crossing", "pieton": "pedestrian", "pietons": "pedestrians",
    "passage cloute": "crosswalk", "feu tricolore": "traffic light",
    "trotinette": "scooter", "trottinette": "scooter", "skateboard": "skateboard",
    "patins": "skates", "patinage": "skating", "escalier": "stairs",
    "balcon": "balcony", "fenetre": "window", "toit": "roof",
    "cathédrale": "cathedral", "cathedrale": "cathedral", "chapelle": "chapel",
    "palais": "palace", "tour": "tower", "phare": "lighthouse",
    "port": "harbor", "peniche": "barge", "barge": "barge",
    "voilier": "sailboat", "voiliers": "sailboats", "canot": "boat",
    "kayak": "kayak", "surf": "surfing", "baignade": "swimming",
    "ete": "summer", "pluie": "rain", "pleuvoir": "raining",
    "soleil": "sun", "coucher": "sunset", "aube": "dawn",
    "crepuscule": "dusk", "brouillard": "fog", "brume": "mist",
    "orage": "storm", "tempete": "storm", "neige": "snow",
    "enneige": "snowy", "enneigee": "snowy", "flocon": "snowflake",
    "glace": "ice", "verglas": "black ice", "givre": "frost",
    "inondation": "flood", "flaque": "puddle", "pluie battante": "pouring rain",
    "coucher de soleil": "sunset", "lever de soleil": "sunrise",
    "paysage": "landscape", "panorama": "panorama", "vue panoramique": "panorama",
    "riviere": "river", "ruisseau": "stream", "lac": "lake",
    "etang": "pond", "mer": "sea", "plage": "beach", "sable": "sand",
    "galet": "pebble", "galets": "pebbles", "rocher": "rock",
    "falaise": "cliff", "vague": "wave", "vagues": "waves", "ecume": "foam",
    "ile": "island", "port": "port", "cote": "coast", "littoral": "coast",
    "colline": "hill", "montagne": "mountain", "montagnes": "mountains",
    "vallee": "valley", "sentier": "trail", "chemin": "path",
    "champ": "field", "prairie": "prairie", "pre": "meadow",
    "foret": "forest", "bois": "wood", "arbre": "tree", "arbres": "trees",
    "feuille": "leaf", "feuilles": "leaves", "branche": "branch",
    "bambou": "bamboo", "fleur": "flower", "fleurs": "flowers",
    "rose": "rose", "tulipe": "tulip", "bouquet": "bouquet",
    "jardin": "garden", "parc": "park", "serre": "greenhouse",
    "ocean": "ocean", "azur": "blue", "turquoise": "turquoise",
    "tropical": "tropical", "tropicale": "tropical", "exotique": "exotic",
    "desert": "desert", "cactus": "cactus", "palmier": "palm tree",
    "palmiers": "palm trees", "cocotier": "coconut tree",
    "mouette": "seagull", "goeland": "seagull", "cygne": "swan",
    "canard": "duck", "canards": "ducks", "pigeon": "pigeon",
    "pigeons": "pigeons", "corbeau": "crow", "aigle": "eagle",
    "hibou": "owl", "chouette": "owl", "perroquet": "parrot",
    "vache": "cow", "vaches": "cows", "mouton": "sheep", "moutons": "sheep",
    "chevre": "goat", "chevre": "goat", "cochon": "pig", "porc": "pig",
    "lapin": "rabbit", "souris": "mouse", "rat": "rat", "hérisson": "hedgehog",
    "herisson": "hedgehog", "écureuil": "squirrel", "ecureuil": "squirrel",
    "renard": "fox", "loups": "wolves", "ours": "bear", "tigre": "tiger",
    "lion": "lion", "elephant": "elephant", "éléphant": "elephant",
    "girafe": "giraffe", "singe": "monkey", "panda": "panda",
    "kangourou": "kangaroo", "dauphin": "dolphin", "baleine": "whale",
    "requin": "shark", "tortue": "turtle", "grenouille": "frog",
    "papillon": "butterfly", "abeille": "bee", "fourmi": "ant",
    "araignee": "spider", "insecte": "insect", "poisson": "fish",
    "poissons": "fish", "crabe": "crab", "homard": "lobster",
    "coquillage": "seashell", "méduse": "jellyfish", "meduse": "jellyfish",
    "chien": "dog", "chiens": "dogs", "chienne": "dog", "chiot": "puppy",
    "chiot": "puppy", "chat": "cat", "chats": "cats", "chatte": "cat",
    "chaton": "kitten", "chatons": "kittens", "cheval": "horse",
    "chevaux": "horses", "jument": "mare", "poulain": "foal",
    "ane": "donkey", "âne": "donkey", "mulet": "mule",
    "coq": "rooster", "poule": "hen", "poules": "hens", "poussin": "chick",
    "oiseau": "bird", "oiseaux": "birds", "nid": "nest",
    # personnes / métiers / vêtements
    "homme": "man", "hommes": "men", "femme": "woman", "femmes": "women",
    "fille": "girl", "filles": "girls", "garcon": "boy", "garçons": "boys",
    "garcons": "boys", "enfant": "child", "enfants": "children",
    "bebe": "baby", "bébé": "baby", "adolescent": "teenager",
    "personne": "person", "personnes": "people", "gens": "people",
    "foule": "crowd", "passant": "pedestrian", "passants": "pedestrians",
    "piéton": "pedestrian", "pieton": "pedestrian", "piétons": "pedestrians",
    "conducteur": "driver", "chauffeur": "driver", "cycliste": "cyclist",
    "vendeur": "vendor", "vendeuse": "vendor", "marchand": "vendor",
    "client": "customer", "clients": "customers", "cuisinier": "cook",
    "cuisiniere": "cook", "chef": "chef", "serveur": "waiter",
    "musicien": "musician", "musiciens": "musicians", "chanteur": "singer",
    "chanteuse": "singer", "danseur": "dancer", "danseuse": "dancer",
    "danseurs": "dancers", "danseuses": "dancers", "acteur": "actor",
    "peintre": "painter", "artiste": "artist", "spectateur": "spectator",
    "touriste": "tourist", "touristes": "tourists", "famille": "family",
    "couple": "couple", "ami": "friend", "amis": "friends",
    "robe": "dress", "robes": "dresses", "manteau": "coat",
    "manteaux": "coats", "veste": "jacket", "vestes": "jackets",
    "pull": "sweater", "chemise": "shirt", "chemises": "shirts",
    "tshirt": "t-shirt", "pantalon": "trousers", "jean": "jeans",
    "short": "shorts", "jupe": "skirt", "jupes": "skirts",
    "chapeau": "hat", "chapeaux": "hats", "casquette": "cap",
    "bonnet": "beanie", "echarpe": "scarf", "gants": "gloves",
    "lunettes": "glasses", "lunettes de soleil": "sunglasses",
    "chaussures": "shoes", "bottes": "boots", "baskets": "sneakers",
    "sac": "bag", "sacs": "bags", "sac a dos": "backpack",
    "valise": "suitcase", "valises": "suitcases", "parapluie": "umbrella",
    "uniforme": "uniform", "costume": "suit", "costume traditionnel": "traditional costume",
    "masque": "mask", "masques": "masks", "casque": "helmet",
    "gilet": "vest", "tablier": "apron", "combinaison": "overall",
    # nourriture / marché / cuisine
    "nourriture": "food", "repas": "meal", "plat": "dish", "plats": "dishes",
    "cuisine": "kitchen", "cuisinier": "cook", "cuisiner": "cooking",
    "manger": "eating", "mange": "eating", "boire": "drinking", "boit": "drinking",
    "pain": "bread", "baguette": "baguette", "croissant": "croissant",
    "fromage": "cheese", "fromages": "cheeses", "viande": "meat",
    "poulet": "chicken", "poisson": "fish", "poissons": "fish",
    "legume": "vegetable", "legumes": "vegetables", "légumes": "vegetables",
    "fruit": "fruit", "fruits": "fruit", "pomme": "apple", "pommes": "apples",
    "banane": "banana", "oranges": "oranges", "citron": "lemon",
    "tomate": "tomato", "tomates": "tomatoes", "salade": "salad",
    "soupe": "soup", "pates": "pasta", "pâtes": "pasta", "riz": "rice",
    "oeuf": "egg", "oeufs": "eggs", "gateau": "cake", "gâteau": "cake",
    "glace": "ice cream", "cafe": "coffee", "café": "coffee", "the": "tea",
    "thé": "tea", "lait": "milk", "eau": "water", "jus": "juice",
    "biere": "beer", "bière": "beer", "vin": "wine", "brochette": "skewer",
    "brochettes": "skewers", "grillade": "grilled meat", "barbecue": "barbecue",
    "marmite": "cauldron", "casserole": "pot", "poele": "pan",
    "assiette": "plate", "bol": "bowl", "tasse": "cup", "verre": "glass",
    "bouteille": "bottle", "couteau": "knife", "cuillere": "spoon",
    "fourchette": "fork", "four": "oven", "feu": "fire",
    "table": "table", "chaises": "chairs", "tabouret": "stool",
    "etal": "stall", "étal": "stall", "etals": "stalls", "étals": "stalls",
    "marche": "market", "marché": "market", "marches": "markets",
    "marchés": "markets", "epice": "spice", "épice": "spice",
    "epices": "spices", "épices": "spices", "fleuriste": "florist",
    # ville / mobilier / transport
    "ville": "city", "village": "village", "quartier": "neighborhood",
    "batiment": "building", "bâtiment": "building", "batiments": "buildings",
    "bâtiments": "buildings", "immeuble": "building", "immeubles": "buildings",
    "maison": "house", "maisons": "houses", "magasin": "shop",
    "magasins": "shops", "boutique": "shop", "boutiques": "shops",
    "restaurant": "restaurant", "cafe": "cafe", "terrasse": "terrace",
    "musee": "museum", "musée": "museum", "eglise": "church",
    "église": "church", "chateau": "castle", "château": "castle",
    "monument": "monument", "fontaine": "fountain", "pont": "bridge",
    "ponts": "bridges", "tunnel": "tunnel", "rue": "street", "rues": "streets",
    "route": "road", "routes": "roads", "autoroute": "highway",
    "chemin": "path", "sentier": "trail", "piste": "track",
    "trottoir": "sidewalk", "carrefour": "intersection", "place": "square",
    "parking": "parking", "gare": "train station", "station": "station",
    "quai": "platform", "arret": "stop", "arrêt": "stop",
    "tram": "tram", "tramway": "tram", "trams": "trams",
    "bus": "bus", "autobus": "bus", "navette": "shuttle",
    "train": "train", "trains": "trains", "locomotive": "locomotive",
    "wagon": "train car", "voie": "track", "rails": "rails",
    "metro": "subway", "métro": "subway", "voiture": "car",
    "voitures": "cars", "automobile": "car", "auto": "car",
    "vehicule": "vehicle", "véhicule": "vehicle", "camion": "truck",
    "camions": "trucks", "camionnette": "van", "moto": "motorcycle",
    "motos": "motorcycles", "scooter": "scooter", "vélo": "bicycle",
    "velo": "bicycle", "vélos": "bicycles", "velos": "bicycles",
    "bicyclette": "bicycle", "bicyclettes": "bicycles", "trottinette": "scooter",
    "ambulance": "ambulance", "taxi": "taxi", "avion": "airplane",
    "avions": "airplanes", "helicoptere": "helicopter", "hélicoptère": "helicopter",
    "bateau": "boat", "bateaux": "boats", "navire": "ship",
    "ferry": "ferry", "pompiers": "fire engine", "police": "police",
    "circulation": "traffic", "embouteillage": "traffic jam",
    "phare": "headlight", "feu": "traffic light", "feux": "traffic lights",
    "panneau": "sign", "panneaux": "signs", "horloge": "clock",
    "lampe": "lamp", "lampadaire": "street lamp", "banc": "bench",
    "bancs": "benches", "chaise": "chair", "table": "table",
    "abribus": "bus shelter", "cabine": "booth", "telecabine": "cable car",
    "velodrome": "velodrome", "stade": "stadium", "terrain": "field",
    "terrain de sport": "sports field", "piscine": "pool",
    "theatre": "theater", "cinema": "cinema", "salle": "hall",
    "scene": "stage", "scène": "stage", "spectacle": "show",
    "concert": "concert", "festival": "festival", "fete": "festival",
    "fête": "festival", "parade": "parade", "defile": "parade",
    "défilé": "parade", "carnaval": "carnival", "marche": "walk",
    "course": "running", "cyclisme": "cycling", "tour": "tour",
    "match": "match", "football": "soccer", "foot": "soccer",
    "basket": "basketball", "tennis": "tennis", "golf": "golf",
    "manifestation": "demonstration", "cortege": "procession",
    "cortège": "procession", "mariage": "wedding", "anniversaire": "birthday",
    "exposition": "exhibition", "musee": "museum",
    # actions
    "marcher": "walking", "marche": "walking", "courir": "running",
    "court": "running", "courent": "running", "sauter": "jumping",
    "saute": "jumping", "sautent": "jumping", "danser": "dancing",
    "danse": "dancing", "dansent": "dancing", "chanter": "singing",
    "chante": "singing", "chantent": "singing", "jouer": "playing",
    "joue": "playing", "jouent": "playing", "nager": "swimming",
    "nage": "swimming", "plonger": "diving", "grimper": "climbing",
    "escalader": "climbing", "conduire": "driving", "conduit": "driving",
    "rouler": "riding", "pedaler": "cycling", "pédaler": "cycling",
    "traverser": "crossing", "traverse": "crossing", "traversent": "crossing",
    "traversant": "crossing", "attendre": "waiting", "attend": "waiting",
    "attendent": "waiting", "regarder": "watching", "regarde": "watching",
    "parler": "talking", "parle": "talking", "rire": "laughing",
    "rit": "laughing", "dormir": "sleeping", "dort": "sleeping",
    "manger": "eating", "mange": "eating", "mangent": "eating",
    "boire": "drinking", "boit": "drinking", "servir": "serving",
    "acheter": "buying", "vendre": "selling", "porter": "carrying",
    "tirer": "pulling", "pousser": "pushing", "voler": "flying",
    "flotter": "floating", "tomber": "falling", "tombe": "falling",
    "poser": "posing", "posant": "posing", "monter": "climbing",
    "descendre": "descending", "entrer": "entering", "sortir": "leaving",
    "tenir": "holding", "tient": "holding", "porter": "wearing",
    "dessiner": "drawing", "peindre": "painting", "lire": "reading",
    "ecrire": "writing", "écrire": "writing", "travailler": "working",
    "voyager": "traveling", "visiter": "visiting", "fumer": "smoking",
    "telephoner": "talking on the phone", "téléphoner": "talking on the phone",
    # couleurs / attributs
    "rouge": "red", "rouges": "red", "bleu": "blue", "bleue": "blue",
    "bleus": "blue", "bleues": "blue", "vert": "green", "verte": "green",
    "verts": "green", "vertes": "green", "jaune": "yellow", "jaunes": "yellow",
    "noir": "black", "noire": "black", "noirs": "black", "noires": "black",
    "blanc": "white", "blanche": "white", "blancs": "white", "blanches": "white",
    "gris": "grey", "grise": "grey", "grises": "grey", "orange": "orange",
    "orangee": "orange", "rose": "pink", "violet": "purple", "violette": "purple",
    "marron": "brown", "brun": "brown", "brune": "brown", "bruns": "brown",
    "dore": "golden", "doré": "golden", "doree": "golden", "argent": "silver",
    "argente": "silver", "argenté": "silver", "multicolore": "colorful",
    "multicolores": "colorful", "clair": "light", "claire": "light",
    "clairs": "light", "claires": "light", "sombre": "dark", "sombres": "dark",
    "brillant": "bright", "brillante": "bright", "lumineux": "bright",
    "lumineuse": "bright", "neuf": "new", "neuve": "new", "vieux": "old",
    "vieille": "old", "ancien": "old", "ancienne": "old", "jeune": "young",
    "grand": "large", "grande": "large", "grands": "large", "grandes": "large",
    "petit": "small", "petite": "small", "petits": "small", "petites": "small",
    "gros": "big", "grosse": "big", "grosses": "big", "long": "long",
    "longue": "long", "haut": "tall", "haute": "tall", "large": "wide",
    "etroit": "narrow", "étroit": "narrow", "etroite": "narrow",
    "étroite": "narrow", "beau": "beautiful", "belle": "beautiful",
    "beaux": "beautiful", "belles": "beautiful", "joli": "pretty",
    "jolie": "pretty", "jolis": "pretty", "jolies": "pretty",
    "moderne": "modern", "anciens": "old", "historique": "historic",
    "traditionnel": "traditional", "traditionnelle": "traditional",
    "plein": "full", "pleine": "full", "vide": "empty", "ouverts": "open",
    "ouvert": "open", "ouverte": "open", "ferme": "closed", "fermé": "closed",
    "fermee": "closed", "seul": "alone", "seule": "alone", "ensemble": "together",
    "dehors": "outside", "exterieur": "exterior", "intérieur": "interior",
    "en mouvement": "moving", "immobile": "stationary", "assis": "sitting",
    "assise": "sitting", "debout": "standing", "allonge": "lying",
    "allongé": "lying", "allongee": "lying", "courbe": "bent",
    "penche": "leaning", "penchée": "leaning",
    # fonction / grammaire
    "avec": "with", "sans": "without", "sur": "on", "dans": "in",
    "sous": "under", "devant": "in front of", "derriere": "behind",
    "derrière": "behind", "pres": "near", "près": "near", "loin": "far",
    "entre": "between", "beaucoup": "many", "quelques": "some",
    "plusieurs": "several", "un": "", "une": "", "des": "", "le": "",
    "la": "", "les": "", "de": "", "du": "", "au": "", "aux": "",
    "et": "and", "ou": "or", "qui": "", "que": "", "se": "", "sont": "",
    "est": "", "en": "in", "par": "by", "pour": "for", "à": "at", "a": "at",
    "vers": "towards", "depuis": "from", "pendant": "during",
    "autour": "around", "parmi": "among", "contre": "against",
    "fond": "background", "colores": "colorful", "colorees": "colorful",
    "cuisine": "cooking", "tenue": "outfit", "vetements": "clothes",
}


_ADJ = {
    "red", "blue", "green", "yellow", "black", "white", "grey", "orange", "pink",
    "purple", "brown", "golden", "silver", "large", "small", "big", "old", "young",
    "new", "long", "tall", "wide", "narrow", "beautiful", "pretty", "dark", "light",
    "bright", "modern", "empty", "full", "open", "closed", "snowy", "rainy",
    "colorful", "wooden", "historic", "traditional", "patterned", "lively",
    "crowded", "tropical", "aerial", "tabby", "white", "grey",
}

_NORM_RE = re.compile(r"[^a-z0-9àâäéèêëîïôöùûüç' ]+")
_ELISION_RE = re.compile(r"(?<![a-z])(?:l|d|qu|j|n|s|c|m|t)'")


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text or "").lower()
    text = _NORM_RE.sub(" ", text)
    return " ".join(text.split())


def _fold(text: str) -> str:
    """Minuscules sans accents pour la table de traduction (pas le texte public)."""
    decomposed = unicodedata.normalize("NFD", text or "")
    stripped = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    return " ".join(_NORM_RE.sub(" ", stripped.lower()).split())


_PHRASES_F = {_fold(k): v for k, v in _PHRASES.items()}
# Les expressions multi-mots historiquement rangées dans _WORDS restent valables.
for _k, _v in _WORDS.items():
    if " " in _k:
        _PHRASES_F.setdefault(_fold(_k), _v)
_WORDS_F = {_fold(k): v for k, v in _WORDS.items() if " " not in k}


_EN_THE = "zzqthezz"
_EN_A = "zzqazz"


def _translate(text: str) -> str:
    raw = (text or "").lower()
    # Les articles anglais « the » / « a » ne sont pas du français : on les
    # protège avant le pliage (sinon « thé » → the → tea, « à » → a → at).
    raw = re.sub(r"\bthe\b", _EN_THE, raw)
    raw = re.sub(r"\ba\b", _EN_A, raw)
    norm = _fold(_ELISION_RE.sub("", raw))
    placeholders: list[str] = []

    # phrases (avec ou sans accents) : on teste sur la forme pliée
    for phrase in sorted(_PHRASES_F, key=len, reverse=True):
        if phrase and f" {phrase} " in f" {norm} ":
            norm = norm.replace(phrase, f" \u0000{len(placeholders)}\u0000 ", 1)
            placeholders.append(_PHRASES_F[phrase])
    tokens = []
    for raw_tok in norm.split():
        if raw_tok in (_EN_THE, _EN_A):
            tokens.append("the" if raw_tok == _EN_THE else "a")
            continue
        if "\u0000" in raw_tok:
            ph = placeholders[int(raw_tok.strip("\u0000"))]
            tokens.extend(ph.split())
            continue
        tr = _WORDS_F.get(raw_tok)
        if tr is None:
            tr = raw_tok
        if tr:
            tokens.extend(tr.split())
    # réordonne les adjectifs ("dress red" -> "red dress", "dog black" -> "black dog")
    preps = {"the", "a", "and", "or", "with", "without", "on", "in", "under",
             "near", "at", "by", "for", "of"}
    out: list[str] = []
    i = 0
    while i < len(tokens):
        if tokens[i] in _ADJ:
            j = i
            while j < len(tokens) and tokens[j] in _ADJ:
                j += 1
            adjs = tokens[i:j]
            if j < len(tokens) and tokens[j] not in preps:
                out.extend(adjs)
                out.append(tokens[j])
                i = j + 1
            else:
                out.extend(adjs)
                i = j
        elif (tokens[i] not in preps and i + 1 < len(tokens)
              and tokens[i + 1] in _ADJ):
            k = i + 1
            while k < len(tokens) and tokens[k] in _ADJ:
                k += 1
            out.extend(tokens[i + 1:k])
            out.append(tokens[i])
            i = k
        else:
            out.append(tokens[i])
            i += 1
    return " ".join(out).strip()


def expand_query(text: str) -> list[str]:
    """Retourne ``[original]`` ou ``[original, variante anglaise]``."""
    original = " ".join((text or "").split())
    if not original:
        return []
    translated = _translate(original)
    if not translated or translated.casefold() == original.casefold():
        return [original]
    return [original, translated]


def embed_query(embedder, text: str, *, expansion: bool = True,
                expansion_weight: float | None = None) -> tuple[np.ndarray, list[str]]:
    """Embedding de requête, éventuellement moyenné avec sa variante anglaise.

    Renvoie ``(vecteur_normalisé, expansions)``.
    """
    texts = expand_query(text) if expansion else [" ".join((text or "").split())]
    vecs = embedder.embed_text(texts)
    if len(texts) == 1:
        v = np.asarray(vecs[0], dtype=np.float32)
    else:
        w = QUERY_EXPANSION_WEIGHT if expansion_weight is None else float(expansion_weight)
        v = (1.0 - w) * np.asarray(vecs[0], dtype=np.float32) + \
            w * np.asarray(vecs[1], dtype=np.float32)
    n = float(np.linalg.norm(v))
    if n > 1e-12:
        v = v / n
    return v.astype(np.float32), texts


__all__ = ["expand_query", "embed_query", "normalize_text"]
