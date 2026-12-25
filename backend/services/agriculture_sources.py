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
        source("red_gram_water", "Tamil Nadu Agricultural University", "Critical irrigation stages for pigeonpea",
               "https://www.agritech.tnau.ac.in/agriculture/agri_irrigationmgt_criticalstage.html",
               "Flower initiation and pod filling are sensitive stages for pigeonpea (red gram). If water is limited, use stage and actual soil moisture to decide whether supplemental irrigation is needed."),
        source("red_gram_wilt", "Tamil Nadu Agricultural University", "Red gram wilt symptoms",
               "https://www.agritech.tnau.ac.in/crop_protection/red_gram_disease/red_gram_d4.html",
               "Patchy wilting and internal browning in the stem or root may be consistent with wilt. Wilting alone does not establish a disease; compare wet and dry areas and seek field assessment."),
        source("red_gram_mosaic", "Tamil Nadu Agricultural University", "Red gram sterility mosaic symptoms",
               "https://www.agritech.tnau.ac.in/crop_protection/red_gram_disease/red_gram_d6.html",
               "Leaf mosaic, short growth and reduced flowering can be consistent with sterility mosaic. The combination and field distribution matter; ask about stage and whether nearby plants flower normally."),
        source("pearl_millet", "ICAR–Indian Institute of Millets Research", "Pearl millet water management",
               "https://millets.res.in/pub/2026/GAP-English.pdf#page=34",
               "Pearl millet is mainly rainfed in kharif. If water is available in a prolonged dry spell, tillering, flowering and grain development are stages where protective irrigation can help. Do not apply this stage guidance to every millet."),
        source("small_millets", "ICAR–Indian Institute of Millets Research", "Soil moisture conservation for small millets",
               "https://www.millets.res.in/pub/2022/Good_Agronomic_Practices_2022.pdf#page=80",
               "Small millet species differ. The manual discusses bunding, conservation furrows and retaining crop residues to preserve soil moisture. Ear emergence can be sensitive to stress. Ask whether it is finger, foxtail, little millet, or another species before giving species-specific advice."),
        source("foxtail_millet", "ICAR–Indian Institute of Millets Research", "Foxtail millet water management",
               "https://www.millets.res.in/pub/2026/GAP-English.pdf#page=91",
               "Foxtail millet is generally grown rainfed; a prolonged dry spell, especially before panicle emergence, can still cause stress. Need-based supplemental water depends on local moisture and water availability; avoid quoting fixed days from trials."),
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
