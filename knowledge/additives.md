# Additives PureCart watches for

> RAG source: this file is split into chunks, embedded, and retrieved to ground PureCart's explanations.

These notes are the ones the app retrieves when it explains a flag. They describe the rule the app uses. They are not medical advice.

## Aspartame

Aspartame is an artificial sweetener, also sold as NutraSweet, and labeled E951. PureCart withholds certification when it shows up, along with sucralose and acesulfame K. A diet soda can be low in sugar and still fail the badge for this reason.

## Sucralose

Sucralose is an artificial sweetener, often sold as Splenda, and labeled E955. It is on the certification block list even when the added-sugar line on the label is zero.

## Acesulfame K

Acesulfame potassium, acesulfame-K, and E950 are the same sweetener. Labels often pair it with aspartame. Either one is enough to withhold PureCart Certified.

## Other artificial sweeteners

Saccharin, neotame, advantame, and cyclamate are not on the certification block list. They still lower the ingredient score, because the list is no longer just the food itself.

## Red 40

Red 40, Allura Red, FD&C Red No. 40, and E129 are the same dye. PureCart treats it as a certification blocker, along with Yellow 5, Yellow 6, and Blue 1.

## Yellow 5

Yellow 5 is tartrazine, also written FD&C Yellow No. 5 or E102. It is on the certification block list.

## Yellow 6

Yellow 6 is sunset yellow, also written FD&C Yellow No. 6 or E110. It is on the certification block list.

## Blue 1

Blue 1 is brilliant blue, also written FD&C Blue No. 1 or E133. It is on the certification block list. Caramel color (E150) is not this dye. Caramel color lowers the ingredient score a little and does not, by itself, block certification.

## Hydrogenated oils

Hydrogenated and partially hydrogenated oils are on the certification block list. Fully hydrogenated oils count too. A phrase like "non-hydrogenated" or "no hydrogenated oils" does not count as a hit.

## High fructose corn syrup

High fructose corn syrup, HFCS, and the label names glucose-fructose syrup and fructose-glucose syrup are treated as the same sweetener. It blocks certification, and the sugar portion of the score drops sharply when it is present. A zero in the added-sugar column does not override the ingredient list.

## Nitrites and nitrates

Sodium nitrite, sodium nitrate, potassium nitrite, potassium nitrate, and E249 through E252 block certification when the product is a meat, such as bacon, ham, sausage, or deli meat. In a non-meat they are noted as a preservative and lower the ingredient score, but they do not by themselves remove the badge. Cultured celery powder is not counted as an added nitrite.

## BHA, BHT, and TBHQ

BHA (butylated hydroxyanisole, E320), BHT (butylated hydroxytoluene, E321), and TBHQ (tert-butylhydroquinone, E319) are preservatives on the certification block list.

## Potassium bromate

Potassium bromate, bromated flour, and E924 block certification. They show up in some packaged breads.

## Carrageenan

Carrageenan, E407, is on the certification block list. It is common in milks, creamers, and some deli meats. "Carrageenan-free" does not count as a hit.

## Markers that lower the score

These do not automatically block certification. Each one lowers the ingredient and processing portions of the score:

- maltodextrin
- modified starch
- artificial flavors
- caramel color
- vanillin
- emulsifiers such as mono- and diglycerides, polysorbate, DATEM, and E471
- cellulose gum
- preservatives such as sodium benzoate, potassium sorbate, and calcium propionate
- protein isolates and hydrolyzed proteins
- flavor enhancers such as monosodium glutamate

A long ingredient list also costs points, even when no single additive is on the block list.
