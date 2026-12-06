const BLINKIT_OTC_SALTS = [
  'paracetamol',
  'acetaminophen',
  'ibuprofen',
  'diclofenac',
  'cetirizine',
  'levocetirizine',
  'loratadine',
  'pantoprazole',
  'omeprazole',
  'rabeprazole',
  'famotidine',
  'loperamide',
  'oral rehydration',
  'calcium',
  'cholecalciferol',
  'vitamin d3',
  'folic acid',
  'domperidone',
  'ranitidine',
  'caffeine',
  'chlorpheniramine',
]

export function isBlinkitOtcMedicine(salt = '') {
  const saltLower = String(salt || '').toLowerCase()
  return Boolean(saltLower) && !saltLower.includes('+') && BLINKIT_OTC_SALTS.some((s) => saltLower.includes(s))
}

export function buildQuickDeliveryLinks(queryText = '') {
  const q = encodeURIComponent(String(queryText || '').trim())
  return [
    { name: 'Blinkit', url: `https://blinkit.com/s/?q=${q}` },
    { name: 'Zepto', url: `https://www.zeptonow.com/search?query=${q}` },
    {
      name: 'Swiggy Instamart',
      url: `https://www.swiggy.com/instamart/search?custom_back=true&query=${q}`,
    },
  ]
}
