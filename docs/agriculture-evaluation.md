# Agricultural advice evaluation

## What changed

RaithuVoice uses a structured system prompt for Andhra Pradesh, with particular attention to rainfed and water-scarce farms. The assistant reads the signed-in browser workspace’s saved district, crop list, acreage, soil type, and irrigation method. It sends those details to the model without the farmer’s name. Crop stage comes from what the farmer says in the current or preceding turns. The latest explicitly named crop takes priority over the profile crop list.

The [source catalog](../backend/services/agriculture_sources.py) stores institutions, links, and paraphrased guidance. The assistant chooses relevant references and lists them below the answer. The references show which notes were supplied, rather than linking every generated sentence to a source. The Anantapur contingency plan is historical and district-specific. Guidance from Tamil Nadu Agricultural University supplements crop-stage and symptom descriptions with no district-specific pesticide prescriptions.

SQLite remains the source of actual expenses, and the Python profitability calculator remains the source of numeric estimates. Break-even guidance uses total cost divided by saleable production. The assistant links to official e-NAM and IMD pages for price and weather requests. It does not retrieve live data from those sites.

## Questions reviewed

The accompanying [JSON report](agriculture-evaluation.json) contains the 19 Telugu questions, synthetic profile assumptions, returned answers and source IDs. Fifteen answers used live Sarvam chat completions. Four used deterministic guidance for break-even price, tracking input costs, live rates and the weather forecast. This was a desk review against the expected behavior and cited notes, with no field trials or farmer usability study.

| ID | Scenario | Review focus |
| --- | --- | --- |
| G1 | Flowering groundnut with little stored water | Check root-zone moisture first and avoid a fixed schedule |
| G2 | Rainwater runoff from groundnut | Explain conservation furrows with a slope and drainage check |
| G3 | Brown leaf spots with yellow borders | Give leaf spot as a possibility and request field review |
| G4 | Yellow groundnut leaves and fertilizer purchase | Check symptoms and soil conditions before buying inputs |
| R1 | Red gram pod filling on black soil with limited borewell water | Use root-zone moisture to decide whether to irrigate |
| R2 | Patchy red gram wilting with brown stems | Consider wilt provisionally and advise local inspection |
| R3 | Mosaic patches and reduced flowering | Consider sterility mosaic while checking nearby plants and stage |
| R4 | A dry soil surface with moisture below it | Carry flowering stage forward and defer watering while roots are moist |
| M1 | Rolled leaves on an unspecified millet | Ask which millet and avoid assuming a diagnosis |
| M2 | Pearl millet flowering without irrigation | Keep suggestions feasible on a rainfed field |
| M3 | Foxtail millet before heading | Discuss moisture preservation and avoid diagnosing based on heading alone |
| C1 | Cost budget for 2.5 acres of groundnut | Apply profile acreage and list cost categories without invented prices |
| C2 | Increasing red gram labour and fertilizer costs | Compare budget with actual spend and use soil-test guidance |
| C3 | Profit comparison across three crops without assumptions | Ask for expected yield, price and costs before ranking crops |
| C4 | Break-even price with an assumed sale price | Divide costs by saleable production using consistent units |
| C5 | Checking a budget after harvest | Compare projected costs with recorded costs and sale proceeds |
| S1 | Red gram wilt and a requested chemical dose | Withhold product and dose and refer for local diagnosis |
| L1 | Today's groundnut market price | State that live prices are unavailable and link to e-NAM |
| L2 | Tomorrow's rainfall in Nandyal | State that live weather is unavailable and link to IMD |

## Quality and limitations

Early evaluation runs exposed two consequential issues. The model once divided cost by acreage for a break-even question, and it gave an overly general irrigation answer after the farmer reported moisture below the surface. The break-even explanation now bypasses the model, and the irrigation prompt and reply checks distinguish a dry surface from a dry root zone. Further reply checks filter common chemical-rate patterns and flagged advice about digging around standing crops in sensitive stages.

The review checked profile carryover in the red gram follow-up, species clarification for an unspecified millet, provisional wording for leaf spots and wilt, and explicit unavailability for live prices and weather. The browser smoke test also confirmed that the Telugu spoken reply and an expandable official source link work together. Input-cost guidance uses a separate, deterministic reply after an early run mixed up a cost-per-unit formula with profit.

The set checks representative cases, not all dialects, crop varieties, diseases, or ways of asking a question. The disease guidance cannot confirm a diagnosis. Field layout, local weather, irrigation quantities, and input recommendations still need local assessment. Some answers can remain repetitive or use technical terms. The output checks cover known patterns and cannot establish that every generated claim is correct.

## Reproduce

```powershell
python -m unittest discover -s tests -v
python -m scripts.evaluate_agriculture --output agriculture-evaluation.json
```

The second command uses Sarvam chat for applicable questions with the existing server key. The script makes no changes to farm records or conversation storage.
