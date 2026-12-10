"""Rules a person might want to edit: the certification list, weights, stores.

The certification list is the one the score treats as an automatic no.
Synonyms and E-numbers live here so the matcher does not grow its own copies.
"""

DEFAULT_MODEL = "grok-4.7"
API_BASE = "https://api.x.ai/v1"

# Grocery weights. They need to add up to 1.
GROCERY_WEIGHTS = {
    "ingredients": 0.40,
    "sugar": 0.20,
    "processing": 0.20,
    "macros": 0.20,
}

# Fast food is scored inside one menu, so processing counts less and the
# plate's protein, sodium, and sugar count more.
FAST_FOOD_WEIGHTS = {
    "ingredients": 0.35,
    "sugar": 0.25,
    "processing": 0.10,
    "macros": 0.30,
}

# Each disqualifier blocks PureCart Certified, whatever the numeric score is.
# `only_meat` is for additives that are a problem in meats specifically.
DISQUALIFIERS = [
    {
        "id": "aspartame",
        "label": "aspartame",
        "patterns": [r"aspartame", r"nutrasweet", r"\b(?:e\s*-?\s*)?951\b"],
    },
    {
        "id": "sucralose",
        "label": "sucralose",
        "patterns": [r"sucralose", r"splenda", r"\b(?:e\s*-?\s*)?955\b"],
    },
    {
        "id": "acesulfame_k",
        "label": "acesulfame K",
        "patterns": [
            r"acesulfame[\s-]*k\b",
            r"acesulfame potassium",
            r"\b(?:e\s*-?\s*)?950\b",
        ],
    },
    {
        "id": "red_40",
        "label": "Red 40",
        "patterns": [
            r"(?<![a-z])red\s*(?:no\.?\s*|#\s*)?40\b",
            r"allura red",
            r"fd\s*&\s*c\s*red\s*(?:no\.?\s*)?40\b",
            r"\b(?:e\s*-?\s*)?129\b",
        ],
    },
    {
        "id": "yellow_5",
        "label": "Yellow 5",
        "patterns": [
            r"(?<![a-z])yellow\s*(?:no\.?\s*|#\s*)?5\b",
            r"tartrazine",
            r"fd\s*&\s*c\s*yellow\s*(?:no\.?\s*)?5\b",
            r"\b(?:e\s*-?\s*)?102\b",
        ],
    },
    {
        "id": "yellow_6",
        "label": "Yellow 6",
        "patterns": [
            r"(?<![a-z])yellow\s*(?:no\.?\s*|#\s*)?6\b",
            r"sunset yellow",
            r"fd\s*&\s*c\s*yellow\s*(?:no\.?\s*)?6\b",
            r"\b(?:e\s*-?\s*)?110\b",
        ],
    },
    {
        "id": "blue_1",
        "label": "Blue 1",
        "patterns": [
            r"(?<![a-z])blue\s*(?:no\.?\s*|#\s*)?1\b",
            r"brilliant blue\b",
            r"fd\s*&\s*c\s*blue\s*(?:no\.?\s*)?1\b",
            r"\b(?:e\s*-?\s*)?133\b",
        ],
    },
    {
        "id": "hydrogenated_oil",
        "label": "hydrogenated oil",
        "patterns": [r"hydrogenated"],
    },
    {
        "id": "hfcs",
        "label": "high fructose corn syrup",
        "patterns": [
            r"high[\s-]+fructose corn syrup",
            r"\bhfcs\b",
            r"fructose[\s-]+glucose syrup",
            r"glucose[\s-]+fructose syrup",
        ],
    },
    {
        "id": "nitrite",
        "label": "added nitrite or nitrate",
        "only_meat": True,
        "patterns": [
            r"sodium nitrite",
            r"sodium nitrate",
            r"potassium nitrite",
            r"potassium nitrate",
            r"\b(?:e\s*-?\s*)?249\b",
            r"\b(?:e\s*-?\s*)?250\b",
            r"\b(?:e\s*-?\s*)?251\b",
            r"\b(?:e\s*-?\s*)?252\b",
        ],
    },
    {
        "id": "bha",
        "label": "BHA",
        "patterns": [r"\bbha\b", r"butylated hydroxyanisole", r"\b(?:e\s*-?\s*)?320\b"],
    },
    {
        "id": "bht",
        "label": "BHT",
        "patterns": [r"\bbht\b", r"butylated hydroxytoluene", r"\b(?:e\s*-?\s*)?321\b"],
    },
    {
        "id": "tbhq",
        "label": "TBHQ",
        "patterns": [
            r"\btbhq\b",
            r"tert(?:iary)?[\s-]*butylhydroquinone",
            r"\b(?:e\s*-?\s*)?319\b",
        ],
    },
    {
        "id": "potassium_bromate",
        "label": "potassium bromate",
        "patterns": [r"potassium bromate", r"bromated flour", r"\b(?:e\s*-?\s*)?924[a-z]?\b"],
    },
    {
        "id": "carrageenan",
        "label": "carrageenan",
        "patterns": [r"carrageenan", r"\b(?:e\s*-?\s*)?407\b"],
    },
]

# Phrases that mention sugar but are not added sugar.
SUGAR_IGNORE = [
    "sugar snap peas",
    "sugar snap pea",
    "no sugar added",
    "no added sugar",
    "sugar free",
    "sugar-free",
    "unsweetened",
]

# Longer phrases are listed first on purpose. "coconut sugar" has to win
# over the bare word "sugar", and the matcher walks this list in order.
SWEETENERS = {
    "refined": [
        "high fructose corn syrup",
        "glucose-fructose syrup",
        "glucose fructose syrup",
        "fructose-glucose syrup",
        "fructose glucose syrup",
        "evaporated cane juice",
        "dried cane syrup",
        "brown rice syrup",
        "crystalline fructose",
        "confectioners sugar",
        "powdered sugar",
        "corn syrup solids",
        "invert cane sugar",
        "barley malt syrup",
        "cane sugar",
        "brown sugar",
        "invert sugar",
        "icing sugar",
        "beet sugar",
        "raw sugar",
        "turbinado sugar",
        "demerara sugar",
        "cane juice",
        "cane syrup",
        "corn syrup",
        "glucose syrup",
        "rice syrup",
        "malt syrup",
        "golden syrup",
        "sorghum syrup",
        "dextrose",
        "fructose",
        "sucrose",
        "maltose",
        "glucose",
        "sugar",
    ],
    "less_refined": [
        "coconut palm sugar",
        "white grape juice concentrate",
        "apple juice concentrate",
        "grape juice concentrate",
        "pear juice concentrate",
        "orange juice concentrate",
        "fruit juice concentrate",
        "juice concentrate",
        "coconut sugar",
        "coconut nectar",
        "maple syrup",
        "maple sugar",
        "agave nectar",
        "agave syrup",
        "date syrup",
        "date sugar",
        "honey",
        "agave",
        "molasses",
        "panela",
        "jaggery",
        "sucanat",
    ],
    "artificial": [
        "acesulfame potassium",
        "acesulfame k",
        "sodium cyclamate",
        "aspartame",
        "sucralose",
        "saccharin",
        "acesulfame",
        "neotame",
        "advantame",
        "cyclamate",
    ],
    "alternative": [
        "stevia leaf extract",
        "steviol glycosides",
        "rebaudioside a",
        "rebaudioside m",
        "monk fruit extract",
        "monk fruit",
        "luo han guo",
        "erythritol",
        "xylitol",
        "sorbitol",
        "maltitol",
        "mannitol",
        "isomalt",
        "lactitol",
        "allulose",
        "tagatose",
        "sugar alcohol",
        "stevia",
        "reb a",
    ],
    "natural": [
        "date paste",
        "fruit puree",
        "strawberries",
        "blueberries",
        "cherries",
        "dates",
        "banana",
        "apple",
        "raisin",
        "mango",
        "berries",
        "fig",
        "milk",
    ],
}

# Markers that pull the ingredient score down but do not, on their own,
# block certification. `light` ones are common and get a smaller deduction.
MARKERS = [
    ("maltodextrin", r"maltodextrin", False),
    ("modified starch", r"modified(?:\s+\w+){0,2}\s+starch", False),
    ("artificial flavor", r"artificial(?:ly)?\s+flavou?r", False),
    ("caramel color", r"caramel colou?r|\be\s*-?\s*150[a-d]?\b", True),
    ("vanillin", r"\bvanillin\b", True),
    (
        "emulsifier",
        r"mono-?\s*(?:and|&)?\s*di-?glycerides|\bmonoglycerides\b|\bdiglycerides\b|"
        r"polysorbate|\bdatem\b|sodium stearoyl lactylate|"
        r"\be\s*-?\s*471\b|\be\s*-?\s*472[a-z]?\b|\be\s*-?\s*476\b",
        False,
    ),
    (
        "cellulose gum",
        r"cellulose gum|carboxymethyl\s*cellulose|\be\s*-?\s*466\b",
        False,
    ),
    (
        "preservative",
        r"sodium benzoate|potassium benzoate|potassium sorbate|calcium propionate|"
        r"propyl gallate|\be\s*-?\s*211\b|\be\s*-?\s*202\b|\be\s*-?\s*282\b",
        False,
    ),
    ("protein isolate", r"protein isolate|hydroly[sz]ed", False),
    (
        "flavor enhancer",
        r"monosodium glutamate|\bmsg\b|disodium inosinate|disodium guanylate|"
        r"\be\s*-?\s*621\b",
        False,
    ),
    ("interesterified fat", r"interesterified", False),
]

# Artificial sweeteners that are not on the certification block list.
# They still lower the ingredient score.
OTHER_ARTIFICIAL_SWEETENERS = [
    "saccharin",
    "neotame",
    "advantame",
    "cyclamate",
    "sodium cyclamate",
]

MEAT_CATEGORIES = {"bacon & sausage", "ham & deli meat"}

MEAT_WORDS = (
    "bacon",
    "ham",
    "sausage",
    "pepperoni",
    "salami",
    "prosciutto",
    "frankfurter",
    "hot dog",
    "beef",
    "pork",
    "turkey",
    "chicken",
    "jerky",
    "pastrami",
    "bologna",
    "chorizo",
    "meat",
    "steak",
)

# category -> (item type used by the macro rubric, grocery-list group)
CATEGORY_META = {
    "soda": ("drink", "drinks"),
    "sparkling water": ("drink", "drinks"),
    "energy drinks": ("drink", "drinks"),
    "fruit juice": ("drink", "drinks"),
    "iced tea": ("drink", "drinks"),
    "kombucha": ("drink", "drinks"),
    "milk": ("dairy", "dairy or alternatives"),
    "plant-based milk": ("dairy", "dairy or alternatives"),
    "yogurt": ("dairy", "dairy or alternatives"),
    "cheese": ("dairy", "dairy or alternatives"),
    "coffee creamer": ("condiment", "pantry or seasonings"),
    "bread": ("grain", "grains and carbs"),
    "tortillas": ("grain", "grains and carbs"),
    "pasta": ("grain", "grains and carbs"),
    "rice": ("grain", "grains and carbs"),
    "oats & oatmeal": ("grain", "grains and carbs"),
    "breakfast cereal": ("grain", "grains and carbs"),
    "granola & muesli": ("grain", "grains and carbs"),
    "pancake & waffle mix": ("grain", "grains and carbs"),
    "frozen vegetables": ("produce", "produce"),
    "dried fruit": ("produce", "produce"),
    "applesauce": ("produce", "produce"),
    "canned tuna": ("protein", "proteins"),
    "tofu": ("protein", "proteins"),
    "canned beans": ("protein", "proteins"),
    "bacon & sausage": ("protein", "proteins"),
    "ham & deli meat": ("protein", "proteins"),
    "peanut butter": ("protein", "proteins"),
    "nut & seed butters": ("protein", "proteins"),
    "nuts & trail mix": ("snack", "snacks"),
    "chips & crisps": ("snack", "snacks"),
    "crackers": ("snack", "snacks"),
    "crackers & cookies": ("snack", "snacks"),
    "pretzels": ("snack", "snacks"),
    "popcorn": ("snack", "snacks"),
    "cereal & protein bars": ("snack", "snacks"),
    "hummus": ("snack", "snacks"),
    "candy": ("dessert", "snacks"),
    "dark chocolate": ("dessert", "snacks"),
    "ice cream": ("dessert", "snacks"),
    "chocolate & hazelnut spreads": ("dessert", "pantry or seasonings"),
    "jam & fruit spreads": ("condiment", "pantry or seasonings"),
    "ketchup": ("condiment", "pantry or seasonings"),
    "mustard": ("condiment", "pantry or seasonings"),
    "mayonnaise": ("condiment", "pantry or seasonings"),
    "hot sauce": ("condiment", "pantry or seasonings"),
    "barbecue sauce": ("condiment", "pantry or seasonings"),
    "salsa": ("condiment", "pantry or seasonings"),
    "salad dressing": ("condiment", "pantry or seasonings"),
    "pasta & tomato sauce": ("condiment", "pantry or seasonings"),
    "honey & maple syrup": ("condiment", "pantry or seasonings"),
    "soup & broth": ("meal", "pantry or seasonings"),
    "frozen pizza": ("meal", "grains and carbs"),
    "olive oil": ("fat", "pantry or seasonings"),
}

GROUP_ORDER = [
    "proteins",
    "produce",
    "grains and carbs",
    "dairy or alternatives",
    "snacks",
    "drinks",
    "pantry or seasonings",
]

# House brands, used as a nudge when someone names a store. National brands
# are still allowed through; these just sort a little higher.
STORE_ALIASES = {
    "walmart": ["walmart", "wal-mart"],
    "target": ["target"],
    "costco": ["costco"],
    "kroger": ["kroger", "fred meyer", "ralphs", "king soopers"],
    "aldi": ["aldi"],
    "whole foods": ["whole foods"],
    "trader joe": ["trader joe"],
    "sam's": ["sam's club", "sams club"],
    "wegmans": ["wegmans"],
    "safeway": ["safeway", "albertsons"],
    "publix": ["publix"],
}

STORE_BRANDS = {
    "walmart": ["great value", "marketside", "equate", "freshness guaranteed"],
    "target": ["good & gather", "good and gather", "favorite day", "market pantry"],
    "costco": ["kirkland"],
    "kroger": ["kroger", "simple truth", "private selection"],
    "aldi": ["simply nature", "specially selected", "clancy", "millville", "friendly farms"],
    "whole foods": ["365", "whole foods"],
    "trader joe": ["trader joe"],
    "sam's": ["member's mark", "members mark"],
    "wegmans": ["wegmans"],
    "safeway": ["signature select", "o organics", "open nature"],
    "publix": ["publix"],
}

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
