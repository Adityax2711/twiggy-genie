export interface CuisineMeta {
  name: string
  emoji: string
  bg: string
  accent: string
  image: string
}

export const CUISINES: CuisineMeta[] = [
  {
    name: 'South Indian',
    emoji: '🥞',
    bg: '#FEF8E4',
    accent: '#8A6912',
    image:
      'https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=800&q=80',
  },
  {
    name: 'North Indian',
    emoji: '🍛',
    bg: '#FEF0EC',
    accent: '#C2573E',
    image:
      'https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=800&q=80',
  },
  {
    name: 'Biryani',
    emoji: '🍚',
    bg: '#F3EFFB',
    accent: '#6F58A3',
    image:
      'https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=800&q=80',
  },
  {
    name: 'Chinese',
    emoji: '🥡',
    bg: '#EEF4ED',
    accent: '#4F744D',
    image:
      'https://images.unsplash.com/photo-1585032226651-759b368d7246?auto=format&fit=crop&w=800&q=80',
  },
  {
    name: 'Street Food',
    emoji: '🌮',
    bg: '#FEF0EC',
    accent: '#C2573E',
    image:
      'https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&w=800&q=80',
  },
  {
    name: 'Desserts',
    emoji: '🍨',
    bg: '#F3EFFB',
    accent: '#6F58A3',
    image:
      'https://images.unsplash.com/photo-1551024506-0bccd828d307?auto=format&fit=crop&w=800&q=80',
  },
  {
    name: 'Healthy',
    emoji: '🥗',
    bg: '#EEF4ED',
    accent: '#4F744D',
    image:
      'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=800&q=80',
  },
  {
    name: 'Seafood',
    emoji: '🦐',
    bg: '#FEF8E4',
    accent: '#8A6912',
    image:
      'https://images.unsplash.com/photo-1615141982883-c7ad0e69fd62?auto=format&fit=crop&w=800&q=80',
  },
]

const CUISINE_MAP = new Map(CUISINES.map((c) => [c.name.toLowerCase(), c]))

export function getCuisineMeta(cuisine: string): CuisineMeta {
  return (
    CUISINE_MAP.get(cuisine.toLowerCase()) || {
      name: cuisine,
      emoji: '🍽️',
      bg: '#FEF8E4',
      accent: '#344638',
      image:
        'https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=800&q=80',
    }
  )
}

export function formatINR(amount: number): string {
  return `₹${amount.toLocaleString('en-IN')}`
}

export const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
