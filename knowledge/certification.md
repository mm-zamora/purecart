# PureCart Certified

> RAG source: this file is split into chunks, embedded, and retrieved to ground PureCart's explanations.

Certified means the score is 80 or above and the ingredient list does not contain any of the following:

- artificial sweeteners: aspartame, sucralose, acesulfame K, including NutraSweet, Splenda, and E950, E951, E955
- artificial colors: Red 40, Yellow 5, Yellow 6, Blue 1, including the common E-numbers E129, E102, E110, and E133
- hydrogenated or partially hydrogenated oils
- high fructose corn syrup, including HFCS and glucose-fructose syrup
- added nitrites or nitrates in meats, including sodium nitrite and E249 through E252
- BHA, BHT, and TBHQ
- potassium bromate
- carrageenan

Synonyms live in one list in the config file so the app and these notes stay in step.

## What certification is not

It is not a medical clearance, a diet prescription, or a claim that a food is healthy for every person. It is a shopping filter: short lists, less added sugar, less processing, and none of the additives above.

A missing badge usually has a specific reason, and the product card names it. If the reason is a blocked additive, the ingredient is highlighted. If the reason is the score, the sugar line and the processing of the list are the first place to look.

## Grocery lists

Smart Cart only puts Certified products on the list. If the dataset does not have a certified match for something, that slot stays empty rather than filling in a food that failed the filter.
