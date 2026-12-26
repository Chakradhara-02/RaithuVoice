export const assessmentPath = "/farm/crop-assessment";
export const mediaLimit = 8 * 1024 * 1024;
export const recordingSeconds = 25;

export const assessmentOptions = {
  crop: [
    ["groundnut", "Groundnut", "వేరుశనగ"], ["red_gram", "Red gram", "కంది"],
    ["finger_millet", "Finger millet", "రాగి"], ["pearl_millet", "Pearl millet", "సజ్జ"],
    ["millet", "Other or unknown millet", "ఇతర లేదా తెలియని చిరుధాన్యం"], ["other", "Other crop", "ఇతర పంట"],
  ],
  stage: [
    ["seedling", "Seedling", "మొలక దశ"], ["vegetative", "Vegetative", "పెరుగుదల దశ"],
    ["flowering", "Flowering", "పూత దశ"], ["filling", "Pod or grain filling", "కాయలు లేదా గింజలు నిండే దశ"],
    ["mature", "Mature", "పక్వ దశ"], ["unknown", "Unknown", "తెలియదు"],
  ],
  part: [
    ["leaves", "Leaves", "ఆకులు"], ["stem", "Stem", "కాండం"], ["roots", "Roots", "వేర్లు"],
    ["pods_or_head", "Pods or grain head", "కాయలు లేదా కంకి"], ["whole_plant", "Whole plant", "మొక్క మొత్తం"],
    ["unknown", "Unknown", "తెలియదు"],
  ],
  distribution: [
    ["few", "A few plants", "కొన్ని మొక్కలు"], ["patches", "Several patches", "కొన్ని ప్రాంతాలు"],
    ["spreading", "Spreading quickly", "వేగంగా వ్యాపిస్తోంది"], ["widespread", "Most of the field", "పొలంలో ఎక్కువ భాగం"],
    ["unknown", "Unknown", "తెలియదు"],
  ],
  soil_moisture: [
    ["dry", "Dry", "పొడిగా"], ["moist", "Moist", "తడిగా"], ["waterlogged", "Standing water", "నీరు నిలిచింది"],
    ["unknown", "Unknown", "తెలియదు"],
  ],
} as const;

export const assessmentFields = [
  ["crop", "Crop", "పంట"],
  ["stage", "Growth stage", "పంట దశ"],
  ["part", "Affected plant part", "దెబ్బతిన్న మొక్క భాగం"],
  ["distribution", "How widely is it affected?", "ఎంత భాగం దెబ్బతింది?"],
  ["soil_moisture", "Observed soil moisture", "చూసిన నేల తేమ"],
] as const;

export const emptyAssessment = {
  crop: "", stage: "unknown", part: "unknown", distribution: "unknown", soil_moisture: "unknown",
  duration_days: "", field_conditions: "", description: "",
};

export type AssessmentDraft = typeof emptyAssessment;
export type AssessmentResult = {
  summary: string;
  uncertainty: "insufficient" | "limited" | "preliminary";
  image_quality: "clear" | "limited" | "unusable" | null;
  observations: { label: string; evidence: "photo" | "reported" | "both" }[];
  possible_causes: { label: string; why_consider: string; source_id: string }[];
  next_observations: string[];
  guidance: string[];
  seek_local_help: boolean;
  sources: { id: string; title: string; institution: string; url: string }[];
  transcript: string | null;
  image_unavailable: boolean;
  voice_unavailable: boolean;
};

export const privacyCopy = [
  "Share only crop photos and field details. Avoid faces, documents and private surroundings. RaithuVoice removes photo metadata and sends the photo and any recording to Sarvam. The app does not save the files or result to your farm records. You can remove attachments before sending and clear the result afterward.",
  "పంట ఫోటోలు, పొలం వివరాలు మాత్రమే పంపండి. ముఖాలు, పత్రాలు, వ్యక్తిగత ప్రదేశాలు కనిపించకుండా చూడండి. రైతువాయిస్ ఫోటోలోని అదనపు సమాచారాన్ని తీసివేసి ఫోటో, రికార్డింగ్‌ను సర్వంకు పంపుతుంది. ఫైళ్లు, ఫలితం మీ పొలం రికార్డుల్లో సేవ్ కావు. పంపే ముందు ఫైళ్లను, తర్వాత ఫలితాన్ని తొలగించవచ్చు.",
] as const;

export function assessmentReady(draft: AssessmentDraft, hasMedia: boolean, consent: boolean) {
  return consent && !!draft.crop && /^\d{1,3}$/.test(draft.duration_days) && Number(draft.duration_days) <= 365
    && (hasMedia || !!draft.description.trim());
}

export function assessmentDetails(draft: AssessmentDraft, language: "te" | "en", consent: boolean) {
  return JSON.stringify({ ...draft, duration_days: Number(draft.duration_days), language: language + "-IN", consent });
}
