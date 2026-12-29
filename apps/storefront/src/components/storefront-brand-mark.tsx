export function StorefrontBrandMark({ className = "h-9 w-9" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 40 40"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <rect width="40" height="40" rx="11" fill="#15803D" />
      <path
        d="M10.5 16L12.4 10.5H27.6L29.5 16"
        stroke="#DCFCE7"
        strokeWidth="2.1"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M10.5 16H29.5V27.2C29.5 28.4 28.5 29.4 27.3 29.4H12.7C11.5 29.4 10.5 28.4 10.5 27.2V16Z"
        fill="#FFFFFF"
        fillOpacity="0.16"
        stroke="#FFFFFF"
        strokeWidth="2.1"
        strokeLinejoin="round"
      />
      <path
        d="M16 20.4C16 22.6 17.8 24.4 20 24.4C22.2 24.4 24 22.6 24 20.4"
        stroke="#FFFFFF"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
    </svg>
  );
}
