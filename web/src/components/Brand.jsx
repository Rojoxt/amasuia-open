export default function Brand({ className = 'w-36' }) {
  return (
    <span className={`block aspect-[6/1] overflow-hidden ${className}`}>
      <img
        src="/amasuia.webp"
        alt="AmasuIA"
        className="size-full object-cover scale-110"
      />
    </span>
  )
}
