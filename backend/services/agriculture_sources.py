from dataclasses import dataclass

from backend.models.agriculture import SourceReference


@dataclass(frozen=True)
class Source:
    reference: SourceReference
    note: str


def source(id: str, institution: str, title: str, url: str, note: str) -> Source:
    return Source(SourceReference(id=id, institution=institution, title=title, url=url), note)


SOURCES = {
    item.reference.id: item
    for item in (
        source("anantapur_dryland", "ICAR–CRIDA and ANGRAU", "Anantapur crop contingency plan",
               "https://www.icar-crida.res.in/CP-2012/statewiseplans/Andhra%20pradesh%20%28Pdf%29/ANGRAU%2C%20Hyderabad/AP14-Anantapur%2031.1.2011.pdf#page=12",
               "Historical Anantapur plan. During a reproductive-stage dry spell on shallow red soil, harvested rainwater can provide protective irrigation for a groundnut–red gram system where available. This is a conditional practice, not a current district advisory or a fixed schedule."),
        source("groundnut_furrows", "ICAR–CRIDA", "Conservation furrows in rainfed groundnut",
               "https://www.icar-crida.res.in/assets_c/img/Success_Stories/Success%20stories%20book%20Prints%20FINAL%20PROOF%20%2021-3-2024%20%281%29_compressed_compressed%204.48mb.pdf#page=21",
               "On-farm work in Ananthapuramu used conservation furrows to capture runoff and retain soil moisture in rainfed groundnut. Furrow placement depends on field slope, soil, and drainage; check local suitability. Never promise the trial results."),
        source("groundnut_water", "ANGRAU", "Moisture stress in groundnut",
               "https://angrau.ac.in/downloads/Publications/JoR%20ANGRAU-%20Jan-March%20Vol%2051%281%29%2C%202023.pdf#page=43",
               "Flowering and pod filling in groundnut are sensitive to water stress. Consider the stage, root-zone moisture, recent observed rain, drainage, and available water when planning protective irrigation. Do not turn an experimental schedule into a universal prescription."),
        source("groundnut_symptoms", "Tamil Nadu Agricultural University", "Groundnut leaf spots and other symptoms",
               "https://agritech.tnau.ac.in/org_farm/orgfarm_prac_agri_groundnut_diseases.html",
               "Brown leaf spots, sometimes with yellow margins, can be consistent with early leaf spot; smaller dark spots can be consistent with late leaf spot. General yellowing has other causes, including nutrient problems. A description alone cannot diagnose it."),
        source("groundnut_establishment", "Tamil Nadu Agricultural University", "Groundnut crop production and maturity",
               "https://agritech.tnau.ac.in/CropProduction/Oilseeds/oilseeds_groundnut01.html",
               "Groundnut management distinguishes establishment, flowering, peg development, pod development and maturity. Choose sound seed of a variety suited to the local season and production system. Later soil disturbance can damage pegs and developing pods. Before digging, check several pods for filled kernels and darkening inside the shell. Check local establishment and harvest recommendations with extension."),
        source("groundnut_storage", "Tamil Nadu Agricultural University", "Groundnut drying and storage",
               "https://agritech.tnau.ac.in/postharvest/pht_groundnut.html",
               "Clean and dry the pods before storing in breathable bags or aerated bins. Protect dry pods from moisture. If pods are warm, damp or visibly moldy, separate the affected lot and seek local advice rather than mixing it with sound pods."),
        source("groundnut_leaf_miner", "Tamil Nadu Agricultural University", "Groundnut leaf miner signs",
               "https://agritech.tnau.ac.in/crop_protection/groundnut/Crop-production-entomology-2.html",
               "Brown patches and leaflets webbed together can be consistent with leaf miner feeding. Check the webbed leaves for larvae and compare damaged and healthy plants. This pattern alone is not a confirmed diagnosis."),
        source("groundnut_local_seed", "ANGRAU", "Agricultural Research Station, Kadiri",
               "https://angrau.ac.in/ANGRU/Research_Stations.aspx",
               "The Kadiri research station works on locally suitable groundnut varieties and cropping systems. Ask the district KVK or local extension for a variety suitable for the district, sowing season and rainfed or irrigated system. The station directory does not confirm current seed availability."),
        source("red_gram_water", "Tamil Nadu Agricultural University", "Critical irrigation stages for pigeonpea",
               "https://www.agritech.tnau.ac.in/agriculture/agri_irrigationmgt_criticalstage.html",
               "Flower initiation and pod filling are sensitive stages for pigeonpea (red gram). If water is limited, use stage and actual soil moisture to decide whether supplemental irrigation is needed."),
        source("red_gram_wilt", "Tamil Nadu Agricultural University", "Red gram wilt symptoms",
               "https://www.agritech.tnau.ac.in/crop_protection/red_gram_disease/red_gram_d4.html",
               "Patchy wilting and internal browning in the stem or root may be consistent with wilt. Wilting alone does not establish a disease; compare wet and dry areas and seek field assessment."),
        source("red_gram_mosaic", "Tamil Nadu Agricultural University", "Red gram sterility mosaic symptoms",
               "https://www.agritech.tnau.ac.in/crop_protection/red_gram_disease/red_gram_d6.html",
               "Leaf mosaic, short growth and reduced flowering can be consistent with sterility mosaic. The combination and field distribution matter; ask about stage and whether nearby plants flower normally."),
        source("red_gram_seeds", "Tamil Nadu Agricultural University", "Red gram seed quality and production",
               "https://agritech.tnau.ac.in/seed_certification/seed_pul_redgram.html",
               "Choose sound, clean seed with known variety and germination. Keep varieties separate if saving seed. Seed production standards differ from grain production, so check the local season, crop duration and seed purpose before giving specific advice."),
        source("red_gram_harvest", "Directorate of Pulses Development, Government of India", "Pigeonpea production, harvest and storage",
               "https://dpd.gov.in/Pigeonpea.PDF#page=8",
               "Pigeonpea pods turning brown are a maturity cue. Check several plants for whether most pods have matured before cutting. After harvest, dry the plants or pods before threshing, then clean and dry the grain before storage. Use a soil test to guide fertilizer planning."),
        source("red_gram_pests", "ICAR–Indian Institute of Pulses Research", "Pulses health management",
               "https://www.icar-iipr.org.in/pulses-health-management/",
               "Pod borers can damage pigeonpea flowers and pods. Scout the affected parts for larvae or holes and show samples to local extension. Pest identification and crop stage matter before deciding treatment; do not infer the pest from pod damage alone."),
        source("pearl_millet", "ICAR–Indian Institute of Millets Research", "Pearl millet water management",
               "https://millets.res.in/pub/2026/GAP-English.pdf#page=34",
               "Pearl millet is mainly rainfed in kharif. If water is available in a prolonged dry spell, tillering, flowering and grain development are stages where protective irrigation can help. Do not apply this stage guidance to every millet."),
        source("small_millets", "ICAR–Indian Institute of Millets Research", "Soil moisture conservation for small millets",
               "https://www.millets.res.in/pub/2022/Good_Agronomic_Practices_2022.pdf#page=80",
               "Small millet species differ. The manual discusses bunding, conservation furrows and retaining crop residues to preserve soil moisture. Ear emergence can be sensitive to stress. Ask whether it is finger, foxtail, little millet, or another species before giving species-specific advice."),
        source("foxtail_millet", "ICAR–Indian Institute of Millets Research", "Foxtail millet water management",
               "https://www.millets.res.in/pub/2026/GAP-English.pdf#page=91",
               "Foxtail millet is generally grown rainfed; a prolonged dry spell, especially before panicle emergence, can still cause stress. Need-based supplemental water depends on local moisture and water availability; avoid quoting fixed days from trials."),
        source("millet_establishment", "ICAR–Indian Institute of Millets Research", "Seedbed and crop establishment in millets",
               "https://millets.res.in/pub/2019/GAP_manual.pdf#page=20",
               "Seed rate and spacing depend on the millet species, seed size, season and method of sowing. Identify the species before recommending a seed rate or sowing method. A suitable seedbed and good drainage support crop establishment."),
        source("finger_millet_soil", "ICAR–Indian Institute of Millets Research", "Finger millet soil and establishment",
               "https://millets.res.in/pub/2026/GAP-English.pdf#page=75",
               "Finger millet can grow in several soils and generally favours well-drained conditions. Soil texture does not establish nutrient status. Establishment choice also depends on available moisture, and crop-specific nutrients should follow a soil test."),
        source("finger_millet_blast", "ICAR–Indian Institute of Millets Research", "Finger millet blast symptoms",
               "https://millets.res.in/pub/2026/GAP-English.pdf#page=85",
               "Grey-centred leaf spots and dark lesions below the grain head can be signs of finger millet blast. Ask whether damage is on the leaf, neck, or head. Similar-looking symptoms require field assessment."),
        source("pearl_millet_mildew", "ICAR–Indian Institute of Millets Research", "Pearl millet downy mildew signs",
               "https://www.millets.res.in/pub/2026/GAP-English.pdf#page=39",
               "Yellowing leaves with downy growth underneath, or unusually leafy grain heads, can be consistent with downy mildew in pearl millet. Inspect both leaf surfaces and the heads, and ask extension to confirm."),
        source("millet_harvest", "ICAR–Indian Institute of Millets Research", "Millet maturity, drying and storage",
               "https://millets.res.in/pub/2019/GAP_manual.pdf#page=32",
               "Inspect maturity of the grain heads before harvesting; timing and method differ by species. Dry harvested millet and keep cleaned grain in dry storage. Millet stored damp is at greater risk of deterioration. Ask the species and intended storage period before giving precise targets."),
        source("farm_budget", "MANAGE, Ministry of Agriculture and Farmers Welfare", "Farm budgeting and record keeping",
               "https://www.manage.gov.in/publications/eBooks/Revised%20DAESI%20Study%20Material.pdf#page=453",
               "Budget by crop and area. Record costs such as seed, fertilizer, labour, and irrigation; include other applicable expenses like harvest or transport. Compare projected sales against total costs. Use farmer-provided assumptions, keep units consistent, and keep actual recorded costs separate from projections."),
        source("soil_health", "Ministry of Agriculture and Farmers Welfare", "Soil Health Card guidance",
               "https://soilhealth.dac.gov.in/files/Manual/Updated_140723FinalDraftManualClasses6_8.pdf#page=31",
               "Soil Health Cards use test results to guide crop-specific nutrient decisions. Soil colour or a leaf symptom alone is not enough to choose fertilizer. Consult local extension with the report and plot conditions."),
        source("ap_kvk", "ANGRAU", "Andhra Pradesh Krishi Vigyan Kendras",
               "https://angrau.ac.in/ANGRU/KVK.aspx",
               "Local KVKs and agriculture officers can help review field symptoms and adapt recommendations to the district. Show whole plants and close photos of the affected leaves, stems or roots when relevant."),
        source("imd_agromet", "India Meteorological Department", "District agrometeorological advisories",
               "https://mausam.imd.gov.in/responsive/agromet_adv_ser_district_current_lo.php",
               "IMD is an external source for current district forecasts and advisories. The app does not fetch live weather."),
        source("enam_prices", "Ministry of Agriculture and Farmers Welfare", "e-NAM live price information",
               "https://www.enam.gov.in/web/dashboard/live_price",
               "e-NAM is an external source for mandi trade prices. Match the market, date, grade and selling unit. The app does not fetch live prices."),
    )
}
