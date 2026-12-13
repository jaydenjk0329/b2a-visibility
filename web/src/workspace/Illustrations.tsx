// Drawn as separate planes so the label, tape and scan line stay aligned at any size.
export function Parcel({ scanning }: { scanning: boolean }) {
  return (
    <svg className={scanning ? "parcel scanning" : "parcel"} viewBox="0 0 520 456" fill="none" aria-hidden>
      <defs>
        <linearGradient id="lid" x1=".8" y1="0" x2=".3" y2="1">
          <stop stopColor="#e4fbd6" />
          <stop offset=".63" stopColor="#baf2cd" />
          <stop offset="1" stopColor="#95ddbc" />
        </linearGradient>
        <linearGradient id="front" x1="0" y1="1" x2="1" y2=".15">
          <stop stopColor="#2aaa88" />
          <stop offset=".55" stopColor="#62cd9f" />
          <stop offset="1" stopColor="#96e2b2" />
        </linearGradient>
        <linearGradient id="side" x1="1" y1="0" x2=".3" y2="1">
          <stop stopColor="#248e76" />
          <stop offset=".6" stopColor="#08705c" />
          <stop offset="1" stopColor="#005240" />
        </linearGradient>
        <linearGradient id="beam" x1="0" x2="0" y1="0" y2="1">
          <stop stopColor="#b2ff51" stopOpacity="0" />
          <stop offset="1" stopColor="#dcff72" stopOpacity=".55" />
        </linearGradient>
        <pattern id="hatch" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(-26)">
          <path d="M1 0v4" stroke="#e5ffd6" strokeWidth="1.4" />
        </pattern>
        <pattern id="pin" width="17" height="17" patternUnits="userSpaceOnUse">
          <circle cx="1" cy="1" r=".95" fill="#6a9884" />
        </pattern>
        <radialGradient id="mask">
          <stop offset=".46" stopColor="white" />
          <stop offset="1" stopColor="black" />
        </radialGradient>
        <mask id="edge">
          <ellipse cx="260" cy="230" rx="260" ry="226" fill="url(#mask)" />
        </mask>
        <filter id="shadow" x="-60%" width="220%" y="-125%" height="400%">
          <feGaussianBlur stdDeviation="16" />
        </filter>
        <filter id="badge" x="-.6" y="-.6" width="2.2" height="2.4">
          <feDropShadow dx="0" dy="6" stdDeviation="8" floodColor="#144736" floodOpacity=".14" />
        </filter>
        <filter id="paper">
          <feTurbulence type="fractalNoise" baseFrequency=".72" numOctaves="3" stitchTiles="stitch" />
          <feColorMatrix type="saturate" values="0" />
        </filter>
        <clipPath id="parcel-box">
          <path d="m114 140 148-74 147 74v167l-147 75-148-75z" />
        </clipPath>
      </defs>
      <rect width="520" height="456" fill="url(#pin)" mask="url(#edge)" opacity=".51" />
      <g stroke="#7aa797" strokeWidth=".9" strokeDasharray="4 5" opacity=".6">
        <path d="M36 196 424 2M82 8l410 205M36 302l273 137m-96 0 278-140M262 4v440" />
        <path d="m58 316 204 104 204-104M103 124 262 44l158 80" />
      </g>
      <path d="m107 338 151-57 163 58-155 69z" fill="#004b34" fillOpacity=".22" filter="url(#shadow)" />
      <g stroke="#005a48" strokeWidth="1.25" strokeLinejoin="round">
        <path d="M114 140v167l148 75V215z" fill="url(#front)" />
        <path d="M409 140v167l-147 75V215z" fill="url(#side)" />
        <path d="m114 140 148-74 147 74-147 75z" fill="url(#lid)" />
      </g>
      <path d="m115 142 146 74v164m2-164 145-74" stroke="#f0ffcf" opacity=".7" />
      <path d="m188 103 147 75v31" stroke="#006250" strokeWidth="1.3" />
      <path d="m169 113 37-19 148 74-37 19z" fill="#fffcea" opacity=".77" />
      <path d="m317 188 37-19v51l-3-2-4 5-3-2-5 6-4-2-5 5-3-2-5 6-5-1z" fill="#dff2c9" opacity=".87" />
      <path d="M335 179v45" stroke="#009265" opacity=".45" />
      <g transform="matrix(1 .507 0 1 139 198)" fill="#005942">
        <path d="m8 17 27-16 27 16-27 16z" />
        <path
          d="m11 31 24 14 24-14M11 46l24 14 24-14"
          stroke="#005942"
          fill="none"
          strokeWidth="7.7"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <g transform="translate(1 96)">
          <path
            d="M0 12h25M5 8V-6M17 8V-6M1-2l4-5 4 5m4 0 4-5 4 5"
            fill="none"
            stroke="#005942"
            strokeWidth="2.4"
            strokeLinecap="round"
          />
          <path d="M38 12h22v-2H38zm10-2h2V3h-2zm-6-21h14l-2 9q-5 10-10 0z" />
        </g>
      </g>
      <g transform="matrix(1 -.51 0 1 303 276)">
        <rect x="-1" y="-1" width="85" height="62" rx="3" fill="#f6fae8" />
        <path d="M6 8h27m-27 6h42" stroke="#163f34" strokeWidth="2.4" />
        <path d="M67 6h10v10H67z" fill="#163f34" />
        {[2, 1, 3, 1, 2, 4, 1, 3, 1, 2, 2, 1, 1, 3, 2, 4, 1, 2].map((n, i) => (
          <rect key={i} x={6 + i * 4.08} y="23" width={n * 0.86} height="21" fill="#123d32" />
        ))}
        <text
          x="7"
          y="54"
          fontFamily="IBM Plex Mono, monospace"
          letterSpacing="1"
          fontSize="6.5"
          fill="#163f34"
        >
          0 24680 11358 7
        </text>
      </g>
      <g stroke="#276651" strokeWidth="1.2" transform="matrix(1 -.5 1 .5 252 119)">
        <rect width="49" height="36" rx="2.5" fill="#f7ffe8" stroke="none" />
        <path d="M6 7h36M6 11h36M6 15h36M6 23h20M6 27h16" />
      </g>
      <g clipPath="url(#parcel-box)">
        <rect
          width="520"
          height="450"
          filter="url(#paper)"
          opacity=".135"
          style={{ mixBlendMode: "multiply" }}
        />
      </g>
      <g className="beam">
        <path d="M37 236h446" stroke="#15715a" strokeWidth=".9" strokeDasharray="2 4" />
        <path d="M94 186h335v50H94z" fill="url(#beam)" />
        <path d="M89 236h345" stroke="#c8ff6d" strokeWidth="4" />
        <path d="M86 236h351" stroke="#fcfff9" strokeWidth="1.6" />
        <path d="m82 236-9-5v10zm360 0 9-5v10z" fill="#006951" />
      </g>
      <g stroke="#00654e" strokeWidth="2" strokeLinecap="round">
        <path d="M116 79H89q-7 0-7 7v28m359 0V86q0-7-7-7h-27M82 326v28q0 7 7 7h27m291 0h27q7 0 7-7v-28" />
      </g>
      <g filter="url(#badge)" transform="translate(391 120)">
        <circle r="32" fill="#fffffb" stroke="#d7e7db" />
        <circle r="22" fill="#02604b" />
        <path
          d="m-10 0 7 7L11-7"
          stroke="#d1ffa1"
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeWidth="4"
        />
      </g>
      <g stroke="#377b63" strokeWidth="1.45" strokeLinecap="round">
        <path d="M49 160h9m-4.5-4.5v9M361 398h9m-4.5-4.5v9M466 287h8m-4-4v8M162 49h9m-4.5-4.5v9" />
      </g>
    </svg>
  );
}

export function Backpack() {
  return (
    <svg viewBox="0 0 94 94" width="86" height="86" fill="none" aria-hidden>
      <ellipse cx="47" cy="83" rx="28" ry="3.8" fill="#22463a" opacity=".12" />
      <g stroke="#17392f" strokeWidth="2" strokeLinejoin="round">
        <path d="M23 37q-10 10-6 32l8 3 1-29m43-5q11 9 7 31l-8 3-1-29" fill="#627968" />
        <path d="M39 18q0-9 8-9t8 9" strokeWidth="4" />
        <path d="M21 44q-1-28 26-28t26 28l-1 29q0 9-13 9H35q-14 0-14-9z" fill="#315748" />
        <path d="M27 65V38q0-22 20-22t20 22v30" fill="#508067" />
        <path d="M30 48V38q0-18 17-18t17 18v10" strokeWidth="1.4" />
        <path d="M22 67q23 7 50 0v8q0 7-12 7H35q-13 0-13-7z" fill="#c68b4f" />
        <rect x="29" y="48" width="36" height="25" rx="6" fill="#628b6e" />
        <path d="M30 55h34m-8 0v5" />
        <path d="m47 28 7 7-7 7-7-7z" fill="#e8b879" strokeWidth="1.4" />
        <path d="M46 33v4m3-4v4" strokeWidth="1.3" />
      </g>
    </svg>
  );
}
