export interface CuisineMeta {
  name: string
  emoji: string
  bg: string
  accent: string
  image: string
  tagline: string
}

export const CUISINES: CuisineMeta[] = [
  {
    name: 'South Indian',
    emoji: '🥞',
    bg: '#FFF6D6',
    accent: '#7A5400',
    tagline: 'Dosas, idlis & filter coffee',
    image:
      'https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=800&q=80',
  },
  {
    name: 'North Indian',
    emoji: '🍛',
    bg: '#FDEEE9',
    accent: '#A8422B',
    tagline: 'Rich curries & tandoor breads',
    image:
      'https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=800&q=80',
  },
  {
    name: 'Biryani',
    emoji: '🍚',
    bg: '#FFF3E0',
    accent: '#8D5200',
    tagline: 'Aromatic dum rice bowls',
    image:
      'https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=800&q=80',
  },
  {
    name: 'Chinese',
    emoji: '🥡',
    bg: '#E7F7ED',
    accent: '#188A43',
    tagline: 'Wok noodles & crispy starters',
    image:
      'https://images.unsplash.com/photo-1585032226651-759b368d7246?auto=format&fit=crop&w=800&q=80',
  },
  {
    name: 'Street Food',
    emoji: '🌮',
    bg: '#FFF6D6',
    accent: '#7A5400',
    tagline: 'Chaats, rolls & quick bites',
    image:
      'https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&w=800&q=80',
  },
  {
    name: 'Desserts',
    emoji: '🍨',
    bg: '#FDEEE9',
    accent: '#A8422B',
    tagline: 'Sweet treats & classic mithai',
    image:
      'https://images.unsplash.com/photo-1551024506-0bccd828d307?auto=format&fit=crop&w=800&q=80',
  },
  {
    name: 'Healthy',
    emoji: '🥗',
    bg: '#E7F7ED',
    accent: '#188A43',
    tagline: 'Fresh salads & wholesome bowls',
    image:
      'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=800&q=80',
  },
  {
    name: 'Seafood',
    emoji: '🦐',
    bg: '#EAF4FA',
    accent: '#1B5E82',
    tagline: 'Coastal fries & spiced curries',
    image:
      'https://images.unsplash.com/photo-1615141982883-c7ad0e69fd62?auto=format&fit=crop&w=800&q=80',
  },
]

const CUISINE_MAP = new Map(CUISINES.map((c) => [c.name.toLowerCase(), c]))

const DEFAULT_FOOD_IMAGE =
  'https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=800&q=80'

export function getCuisineMeta(cuisine: string): CuisineMeta {
  return (
    CUISINE_MAP.get(cuisine.toLowerCase()) || {
      name: cuisine,
      emoji: '🍽️',
      bg: '#FFF6D6',
      accent: '#263238',
      tagline: 'Freshly prepared daily',
      image: DEFAULT_FOOD_IMAGE,
    }
  )
}

const DISH_KEYWORD_IMAGES: { match: RegExp; url: string }[] = [
  {
    match: /dosa|uttapam/i,
    url: 'https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=600&q=80',
  },
  {
    match: /idli|vada|pongal|upma/i,
    url: 'https://images.unsplash.com/photo-1589301760014-d929f3979dbc?auto=format&fit=crop&w=600&q=80',
  },
  {
    match: /biryani|pulao|rice/i,
    url: 'https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=600&q=80',
  },
  {
    match: /noodle|hakka|chowmein|manchurian|momos|fried rice/i,
    url: 'https://images.unsplash.com/photo-1585032226651-759b368d7246?auto=format&fit=crop&w=600&q=80',
  },
  {
    match: /paneer|tikka|curry|masala|dal|kadai|korma|butter chicken/i,
    url: 'https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=600&q=80',
  },
  {
    match: /naan|roti|paratha|kulcha|chole|bhature/i,
    url: 'https://images.unsplash.com/photo-1626132647523-66f5bf380027?auto=format&fit=crop&w=600&q=80',
  },
  {
    match: /pizza/i,
    url: 'https://images.unsplash.com/photo-1565299624946-b28f40a0ae38?auto=format&fit=crop&w=600&q=80',
  },
  {
    match: /burger|sandwich|wrap|roll/i,
    url: 'https://images.unsplash.com/photo-1568901346375-23c9450c58cd?auto=format&fit=crop&w=600&q=80',
  },
  {
    match: /chaat|samosa|pav|pani puri|bhel|sev|pakora/i,
    url: 'https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&w=600&q=80',
  },
  {
    match: /salad|bowl|quinoa|sprout|smoothie|soup/i,
    url: 'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=600&q=80',
  },
  {
    match: /fish|prawn|crab|seafood|calamari|surmai/i,
    url: 'https://images.unsplash.com/photo-1615141982883-c7ad0e69fd62?auto=format&fit=crop&w=600&q=80',
  },
  {
    match: /cake|brownie|ice cream|kulfi|gulab|halwa|rasmalai|pastry|waffle|dessert|payasam|mousse/i,
    url: 'https://images.unsplash.com/photo-1551024506-0bccd828d307?auto=format&fit=crop&w=600&q=80',
  },
  {
    match: /coffee|tea|chai|lassi|juice|shake|mojito|soda/i,
    url: 'https://images.unsplash.com/photo-1461023058943-07fcbe16d735?auto=format&fit=crop&w=600&q=80',
  },
]

/**
 * Returns a decorative food photograph URL for presentation only.
 * Never infer dietary or allergen safety from dish images or names.
 */
export function getDishImage(dishName: string, cuisine?: string): string {
  for (const entry of DISH_KEYWORD_IMAGES) {
    if (entry.match.test(dishName)) return entry.url
  }
  if (cuisine) return getCuisineMeta(cuisine).image
  return DEFAULT_FOOD_IMAGE
}

export function getFallbackFoodImage(): string {
  return DEFAULT_FOOD_IMAGE
}

export function formatINR(amount: number): string {
  return `₹${amount.toLocaleString('en-IN')}`
}

export function getDietLabel(diet?: string): string {
  switch ((diet || '').toLowerCase()) {
    case 'jain':
      return 'Jain'
    case 'eggetarian':
    case 'egg':
      return 'Eggetarian'
    case 'nonveg':
      return 'Non-Veg'
    default:
      return 'Veg'
  }
}

export const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
