export default function Logo({ size = 24, compact = false }: { size?: number; compact?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2">
      <svg width={size} height={size} viewBox="0 0 120 120" aria-hidden="true">
        <rect width="120" height="120" rx="28" fill="#4f46e5" />
        <path d="M24 60 L98 26 L74 98 L58 72 Z" fill="#ffffff" />
        <path d="M58 72 L98 26 L64 90 Z" fill="#c7d2fe" />
      </svg>
      <span className={`text-sm font-semibold tracking-wide text-indigo-600 ${compact ? "hidden sm:inline" : ""}`}>JOBPILOT</span>
    </span>
  );
}
