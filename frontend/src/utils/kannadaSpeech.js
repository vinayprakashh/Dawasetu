const KN_FORMS = {
  tablet: 'ಮಾತ್ರೆ',
  'sr tablet': 'ಎಸ್ ಆರ್ ಮಾತ್ರೆ',
  capsule: 'ಕ್ಯಾಪ್ಸೂಲ್',
  syrup: 'ಸಿರಪ್',
  liquid: 'ದ್ರವ',
  drops: 'ಹನಿಗಳು',
  injection: 'ಇಂಜೆಕ್ಷನ್',
  powder: 'ಪುಡಿ',
  sachet: 'ಸ್ಯಾಚೆಟ್',
  unit: 'ಯೂನಿಟ್',
}

const KN_CONDITIONS = {
  Headache: 'ತಲೆನೋವು',
  'Body pain': 'ಮೈಕೈ ನೋವು',
  Fever: 'ಜ್ವರ',
  Pain: 'ನೋವು',
  Swelling: 'ಊತ',
  'Joint pain': 'ಕೀಲು ನೋವು',
  'Muscle pain': 'ಸ್ನಾಯು ನೋವು',
  Migraine: 'ಮೈಗ್ರೇನ್',
  Arthritis: 'ಸಂಧಿವಾತ',
  'Period pain': 'ಮುಟ್ಟಿನ ನೋವು',
  'Heart care': 'ಹೃದಯ ಆರೋಗ್ಯ',
  Acidity: 'ಅಸಿಡಿಟಿ',
  Heartburn: 'ಎದೆ ಉರಿ',
  Gas: 'ಗ್ಯಾಸ್',
  'Acid reflux': 'ಆಸಿಡ್ ರಿಫ್ಲಕ್ಸ್',
  Ulcer: 'ಅಲ್ಸರ್',
  GERD: 'ಜಿಇಆರ್‌ಡಿ',
  Nausea: 'ವಾಕರಿಕೆ',
  Vomiting: 'ವಾಂತಿ',
  Bloating: 'ಹೊಟ್ಟೆ ಉಬ್ಬರ',
  'High BP': 'ಅಧಿಕ ರಕ್ತದೊತ್ತಡ',
  Hypertension: 'ರಕ್ತದೊತ್ತಡ',
  'Chest pain': 'ಎದೆ ನೋವು',
  'Heart rate': 'ಹೃದಯ ಬಡಿತ',
  Cholesterol: 'ಕೊಲೆಸ್ಟ್ರಾಲ್',
  'Blood thinner': 'ರಕ್ತ ತೆಳುಗೊಳಿಸುವ ಔಷಧಿ',
  Diabetes: 'ಮಧುಮೇಹ',
  'Blood sugar': 'ಸಕ್ಕರೆ ಕಾಯಿಲೆ',
  'Bacterial infection': 'ಬ್ಯಾಕ್ಟೀರಿಯಾ ಸೋಂಕು',
  Throat: 'ಗಂಟಲು ಸೋಂಕು',
  Ear: 'ಕಿವಿ ಸೋಂಕು',
  UTI: 'ಮೂತ್ರನಾಳದ ಸೋಂಕು',
  Respiratory: 'ಶ್ವಾಸಕೋಶದ ಸೋಂಕು',
  Sinus: 'ಸೈನಸ್',
  Chest: 'ಎದೆ ಸೋಂಕು',
  Stomach: 'ಹೊಟ್ಟೆ ಸೋಂಕು',
  'Stomach infection': 'ಹೊಟ್ಟೆ ಸೋಂಕು',
  Diarrhea: 'ಭೇದಿ',
  Dental: 'ಹಲ್ಲು ನೋವು',
  Acne: 'ಮೊಡವೆ',
  'Worm infection': 'ಹುಳು ಸೋಂಕು',
  'Parasite infection': 'ಪರಾವಲಂಬಿ ಸೋಂಕು',
  'Fungal infection': 'ಫಂಗಲ್ ಸೋಂಕು',
  Allergy: 'ಅಲರ್ಜಿ',
  Sneezing: 'ಸೀನು',
  Cold: 'ಶೀತ',
  Itching: 'ತುರಿಕೆ',
  Hives: 'ಚರ್ಮದ ದದ್ದು',
  Asthma: 'ಅಸ್ತಮಾ',
  Breathing: 'ಉಸಿರಾಟದ ತೊಂದರೆ',
  'Blocked nose': 'ಮೂಗು ಕಟ್ಟುವಿಕೆ',
  'Wet cough': 'ಕಫದ ಕೆಮ್ಮು',
  'Dry cough': 'ಒಣ ಕೆಮ್ಮು',
  Mucus: 'ಕಫ',
  'Chest congestion': 'ಎದೆ ಕಟ್ಟುವಿಕೆ',
  Thyroid: 'ಥೈರಾಯ್ಡ್',
  'Nerve pain': 'ನರಗಳ ನೋವು',
  'Nerve health': 'ನರಗಳ ಆರೋಗ್ಯ',
  'Vitamin B12': 'ವಿಟಮಿನ್ ಬಿ12',
  Depression: 'ಖಿನ್ನತೆ',
  Anxiety: 'ಆತಂಕ',
  Sleep: 'ನಿದ್ರೆ',
  Seizures: 'ಮೂರ್ಛೆ',
  Vertigo: 'ತಲೆಸುತ್ತು',
  Dizziness: 'ತಲೆತಿರುಗುವಿಕೆ',
  'Bone strength': 'ಮೂಳೆ ಬಲ',
  Anemia: 'ರಕ್ತಹೀನತೆ',
  'Stomach cramps': 'ಹೊಟ್ಟೆ ನೋವು',
  Inflammation: 'ಊತ',
}

export function translateFormToKannada(form = '') {
  const key = String(form).trim().toLowerCase()
  return KN_FORMS[key] || form
}

export function translateConditionsToKannada(conditions = []) {
  if (!Array.isArray(conditions)) return []
  return conditions.map((c) => KN_CONDITIONS[c] || c)
}

export function buildMedicineSpeechText(candidate, lang = 'en') {
  if (!candidate) return ''
  if (lang === 'kn') {
    const knForm = translateFormToKannada(candidate.form)
    const knConds = translateConditionsToKannada(candidate.conditions)
    const base = `${candidate.brand}. ಇದರಲ್ಲಿ ${candidate.salt} ${candidate.strength} ${knForm} ಇದೆ.`
    if (knConds.length > 0) {
      return `${base} ಬಳಕೆ: ${knConds.join(', ')}.`
    }
    return base
  }
  const conds = Array.isArray(candidate.conditions) ? candidate.conditions : []
  const base = `${candidate.brand}, ${candidate.salt} ${candidate.strength} ${candidate.form}.`
  return conds.length > 0 ? `${base} For: ${conds.join(', ')}.` : base
}
