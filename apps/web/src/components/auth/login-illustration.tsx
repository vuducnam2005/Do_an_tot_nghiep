export function LoginIllustration() {
  return (
    <div
      aria-hidden="true"
      className="relative overflow-hidden rounded-2xl border border-white/12 bg-[#091B2E] shadow-[0_24px_48px_-16px_rgba(4,12,24,0.65)]"
    >
      {/* Subtle instrument header bar */}
      <div className="flex items-center justify-between border-b border-white/8 bg-[#0C2138]/90 px-3.5 py-2">
        <div className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-white/25" />
          <span className="h-2 w-2 rounded-full bg-white/15" />
          <span className="h-2 w-2 rounded-full bg-white/15" />
          <span className="ml-1.5 text-[11px] font-medium tracking-tight text-slate-300/90">
            Luồng tín hiệu phân tích bán lẻ
          </span>
        </div>

        <div className="flex items-center gap-3 text-[11px] text-slate-300/85">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[#60A5FA]" />
            <span>Thực tế</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[#2DD4BF]" />
            <span>Dự báo</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[#FBBF24]" />
            <span>Tín hiệu</span>
          </span>
        </div>
      </div>

      {/* Architectural data-signal schematic */}
      <div className="px-4 py-3">
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 560 228"
          className="mx-auto block h-auto max-h-[164px] w-full xl:max-h-[188px]"
          fill="none"
        >
          <defs>
            <linearGradient
              id="rs-login-area-cobalt"
              x1="0"
              y1="0"
              x2="0"
              y2="1"
            >
              <stop offset="0%" stopColor="#60A5FA" stopOpacity="0.28" />
              <stop offset="100%" stopColor="#2457D6" stopOpacity="0" />
            </linearGradient>

            <linearGradient
              id="rs-login-band-teal"
              x1="0"
              y1="0"
              x2="1"
              y2="0"
            >
              <stop offset="0%" stopColor="#2DD4BF" stopOpacity="0.16" />
              <stop offset="100%" stopColor="#0F766E" stopOpacity="0.30" />
            </linearGradient>

            <linearGradient
              id="rs-login-bar-cobalt"
              x1="0"
              y1="0"
              x2="0"
              y2="1"
            >
              <stop offset="0%" stopColor="#60A5FA" stopOpacity="0.72" />
              <stop offset="100%" stopColor="#2457D6" stopOpacity="0.18" />
            </linearGradient>

            <linearGradient
              id="rs-login-bar-teal"
              x1="0"
              y1="0"
              x2="0"
              y2="1"
            >
              <stop offset="0%" stopColor="#2DD4BF" stopOpacity="0.78" />
              <stop offset="100%" stopColor="#0F766E" stopOpacity="0.18" />
            </linearGradient>
          </defs>

          {/* Left Medallion pipeline layer plates */}
          <g>
            {/* Layer 1 */}
            <rect
              x="8"
              y="18"
              width="126"
              height="48"
              rx="10"
              fill="#112A45"
              stroke="#244B73"
              strokeWidth="1"
            />
            <rect x="8" y="28" width="3.5" height="28" rx="1.75" fill="#60A5FA" />
            <rect x="24" y="31" width="52" height="7" rx="3.5" fill="#BFDBFE" />
            <rect x="24" y="45" width="84" height="5" rx="2.5" fill="#3B618A" />
            <circle cx="118" cy="34.5" r="3" fill="#60A5FA" />

            {/* Layer 2 */}
            <rect
              x="8"
              y="90"
              width="126"
              height="48"
              rx="10"
              fill="#112A45"
              stroke="#244B73"
              strokeWidth="1"
            />
            <rect x="8" y="100" width="3.5" height="28" rx="1.75" fill="#2DD4BF" />
            <rect x="24" y="103" width="60" height="7" rx="3.5" fill="#99F6E4" />
            <rect x="24" y="117" width="76" height="5" rx="2.5" fill="#3B618A" />
            <circle cx="118" cy="106.5" r="3" fill="#2DD4BF" />

            {/* Layer 3 */}
            <rect
              x="8"
              y="162"
              width="126"
              height="48"
              rx="10"
              fill="#112A45"
              stroke="#244B73"
              strokeWidth="1"
            />
            <rect x="8" y="172" width="3.5" height="28" rx="1.75" fill="#FBBF24" />
            <rect x="24" y="175" width="56" height="7" rx="3.5" fill="#FDE68A" />
            <rect x="24" y="189" width="80" height="5" rx="2.5" fill="#3B618A" />
            <circle cx="118" cy="178.5" r="3" fill="#FBBF24" />
          </g>

          {/* Precision spline connectors from pipeline to analytical canvas */}
          <g strokeWidth="1.75" strokeLinecap="round">
            <path
              d="M134 42 C164 42, 162 114, 192 114"
              stroke="#60A5FA"
              strokeOpacity="0.8"
            />
            <path
              d="M134 114 L192 114"
              stroke="#2DD4BF"
              strokeOpacity="0.9"
            />
            <path
              d="M134 186 C164 186, 162 114, 192 114"
              stroke="#FBBF24"
              strokeOpacity="0.8"
            />
            <circle cx="192" cy="114" r="4" fill="#091B2E" stroke="#60A5FA" strokeWidth="2" />
          </g>

          {/* Main Signal Chart Panel */}
          <rect
            x="192"
            y="12"
            width="360"
            height="204"
            rx="14"
            fill="#0D2238"
            stroke="#224468"
            strokeWidth="1"
          />

          {/* Subtle horizontal coordinate lines */}
          <g stroke="#1C3A5B" strokeWidth="1" strokeDasharray="3 5">
            <line x1="212" y1="54" x2="532" y2="54" />
            <line x1="212" y1="98" x2="532" y2="98" />
            <line x1="212" y1="142" x2="532" y2="142" />
            <line x1="212" y1="186" x2="532" y2="186" />
          </g>

          {/* Forecast horizon split vertical line */}
          <line
            x1="422"
            y1="28"
            x2="422"
            y2="196"
            stroke="#3B618A"
            strokeWidth="1"
            strokeDasharray="4 4"
          />

          {/* Subtle volume bars grounded at chart base */}
          <g>
            <rect x="218" y="176" width="14" height="20" rx="3" fill="url(#rs-login-bar-cobalt)" />
            <rect x="248" y="168" width="14" height="28" rx="3" fill="url(#rs-login-bar-cobalt)" />
            <rect x="278" y="172" width="14" height="24" rx="3" fill="url(#rs-login-bar-cobalt)" />
            <rect x="308" y="156" width="14" height="40" rx="3" fill="url(#rs-login-bar-cobalt)" />
            <rect x="338" y="162" width="14" height="34" rx="3" fill="url(#rs-login-bar-cobalt)" />
            <rect x="368" y="148" width="14" height="48" rx="3" fill="url(#rs-login-bar-cobalt)" />
            <rect x="398" y="142" width="14" height="54" rx="3" fill="url(#rs-login-bar-cobalt)" />
            <rect x="434" y="138" width="14" height="58" rx="3" fill="url(#rs-login-bar-teal)" />
            <rect x="466" y="130" width="14" height="66" rx="3" fill="url(#rs-login-bar-teal)" />
            <rect x="498" y="122" width="14" height="74" rx="3" fill="url(#rs-login-bar-teal)" />
          </g>

          {/* Historical trend area wash */}
          <path
            d="M225 154 C244 148, 260 134, 285 138 C310 142, 326 110, 354 114 C380 118, 398 92, 422 86 L422 196 L225 196 Z"
            fill="url(#rs-login-area-cobalt)"
          />

          {/* Split-conformal forecast uncertainty ribbon */}
          <path
            d="M422 86 C454 74, 488 56, 524 38 L524 76 C488 86, 454 90, 422 86 Z"
            fill="url(#rs-login-band-teal)"
          />

          {/* Historical revenue signal curve */}
          <path
            d="M225 154 C244 148, 260 134, 285 138 C310 142, 326 110, 354 114 C380 118, 398 92, 422 86"
            stroke="#60A5FA"
            strokeWidth="2.75"
            strokeLinecap="round"
            strokeLinejoin="round"
          />

          {/* Forecast trajectory (dashed teal) */}
          <path
            d="M422 86 C456 76, 488 68, 524 56"
            stroke="#2DD4BF"
            strokeWidth="2.75"
            strokeDasharray="6 5"
            strokeLinecap="round"
          />

          {/* Key inflection nodes */}
          <circle cx="285" cy="138" r="3.5" fill="#0D2238" stroke="#93C5FD" strokeWidth="2" />
          <circle cx="354" cy="114" r="3.5" fill="#0D2238" stroke="#93C5FD" strokeWidth="2" />

          {/* Present-day anchor node */}
          <circle cx="422" cy="86" r="8" fill="#60A5FA" fillOpacity="0.16" />
          <circle cx="422" cy="86" r="4.5" fill="#F8FAFC" stroke="#60A5FA" strokeWidth="2.25" />

          {/* Decision Signal Amber Beacon */}
          <circle cx="524" cy="56" r="14" stroke="#FBBF24" strokeOpacity="0.22" strokeWidth="1.5" />
          <circle cx="524" cy="56" r="9" stroke="#FBBF24" strokeOpacity="0.45" strokeWidth="1.5" />
          <circle cx="524" cy="56" r="4.5" fill="#FBBF24" />
        </svg>
      </div>
    </div>
  );
}
