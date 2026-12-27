import { useState } from 'react'
import { getFallbackFoodImage } from '../utils/cuisineVisuals'

interface FoodImageProps {
  src: string
  alt: string
  className?: string
  loading?: 'lazy' | 'eager'
}

export function FoodImage({ src, alt, className, loading = 'lazy' }: FoodImageProps) {
  const [failed, setFailed] = useState(false)
  return (
    <img
      src={failed ? getFallbackFoodImage() : src}
      alt={alt}
      className={className}
      loading={loading}
      onError={() => {
        if (!failed) setFailed(true)
      }}
    />
  )
}
