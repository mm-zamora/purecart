# How the PureCart Score works

> RAG source: this file is split into chunks, embedded, and retrieved to ground PureCart's explanations.

The score runs from 0 to 100. Higher means a cleaner fit for the way PureCart shops. The number is computed in Python from the ingredient list and whatever nutrition numbers are actually available. The assistant does not get to pick the score.

## The four pieces

Ingredient quality and additives are 40% of a grocery score. The product starts at 100 and loses points for certification blockers, ultra-processed markers, other artificial sweeteners, and a long ingredient list.

Added sugar is 20%. Grams of added sugar per 100 g, from Open Food Facts, are used when that field looks trustworthy. If the field is missing or zero but the ingredient list names sugar or high fructose corn syrup, the list wins. Sugar snap peas, "no sugar added", and "unsweetened" are not counted as added sugar. Honey, maple, and coconut sugar sit between refined sugar and no sweetener.

Processing is 20%. NOVA 1 is the top of this piece and NOVA 4 is near the bottom. Ultra-processed markers pull it down further. When NOVA is missing and the list is very short, the piece stays high.

Macro balance is 20%, and it depends on the kind of food. A cooking oil is not punished for being fat. Plain milk is not punished for lactose. A soda is punished for sugar. For packaged foods in this dataset the piece uses sugars per 100 g, because the extract does not include calories, protein, fat, fiber, or sodium. When a per-serving estimate is attached, the card says so.

## Colors and the badge

80 and above is green, 50 to 79 is yellow, and anything under 50 is red. PureCart Certified requires a green score, a readable ingredient list, and none of the additives in the certification list. A product can score in the 80s and still miss the badge if one blocked additive is present.

## Fast food rubric

Restaurant orders use a looser rubric so they can be compared inside one menu. Processing is 10% instead of 20%, and macro balance is 30% instead of 20%. The page says this. The same additive list still blocks certification. Fast food numbers are estimates, not a published menu label, unless a card says otherwise.

## Confidence

A garbled ingredient list, the kind that comes from a bad photo scan, is marked low confidence and cannot be certified. Restaurant items and other AI estimates are marked as estimates and are not treated as label facts.
